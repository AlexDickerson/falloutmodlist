#include "Draw.h"

#include "Shader.h"

// The Windows headers define names that the game library uses too.
#define NOGDI
#ifndef NOMINMAX
#	define NOMINMAX
#endif
#include <Windows.h>

#include <d3d11.h>
#include <objbase.h>
#include <wincodec.h>
#include <wrl/client.h>

#ifdef ERROR
#	undef ERROR
#endif

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <map>
#include <numbers>
#include <optional>
#include <thread>

namespace Draw
{
	namespace
	{
		using Microsoft::WRL::ComPtr;
		using namespace std::chrono_literals;

		using Vertex = RE::BSGraphics::Vertex;
		using Flag = RE::BSShaderProperty::EShaderPropertyFlag;

		constexpr std::uint32_t MEASURE{ 512 };  // pixels a side while finding out how large the model is
		constexpr std::uint32_t LARGEST{ 8192 };
		constexpr std::uint32_t MARGIN{ 16 };
		constexpr std::uint32_t MOST_BONES{ 256 };
		constexpr UINT          SAMPLES{ 4 };
		constexpr std::uint32_t TEXTURE_MOVES{ 0x410 };  // NiTexture::flags: it is loading, or its size is changing

		struct Scene
		{
			std::array<float, 4> toScreen[3], toRight, toTop, toViewer;
		};
		struct MeshSettings
		{
			std::array<float, 4> world[3], uv, tint, specular, options, has, stored;
		};

		// While this exists, the game doesn't use the graphics context. The game does the same for its own textures.
		class RendererLock
		{
		public:
			RendererLock() { RE::BSGraphics::Renderer::GetSingleton()->Lock(); }
			~RendererLock() { RE::BSGraphics::Renderer::GetSingleton()->Unlock(); }
			RendererLock(const RendererLock&) = delete;
			RendererLock& operator=(const RendererLock&) = delete;
		};

		struct Program
		{
			ComPtr<ID3D11VertexShader> shader;
			ComPtr<ID3D11InputLayout>  layout;
		};

		enum class Blend
		{
			Solid,
			Glass,
			Light
		};

		struct Mesh
		{
			ComPtr<ID3D11Buffer>                            vertices, indices, settings, bones;
			UINT                                            stride{ 0 }, count{ 0 }, vertexStart{ 0 }, indexStart{ 0 };
			const Program*                                  program{ nullptr };
			std::array<ComPtr<ID3D11ShaderResourceView>, 4> textures;
			Blend                                           blend{ Blend::Solid };
			RE::NiPoint3                                    middle;
		};

		struct Camera
		{
			RE::NiPoint3 right, top, viewer;
			float        x{ 0 }, y{ 0 };            // the middle of the view along right and top
			float        across{ 1 }, tall{ 1 };    // game units
			float        near_{ 0 }, deep{ 1 };     // along viewer: the closest point, and the depth behind it
		};

		struct Rect
		{
			std::uint32_t x{ 0 }, y{ 0 }, width{ 0 }, height{ 0 };
		};

		struct Pixels
		{
			std::vector<std::uint8_t> data;  // RGBA
			std::uint32_t             width{ 0 }, height{ 0 };
		};

		std::array<float, 4> Row(const RE::NiPoint3& a_x, float a_w) { return { a_x.x, a_x.y, a_x.z, a_w }; }

		// The transform as three rows. Read off by using it, so it doesn't matter how the game stores the matrix.
		void Rows(const RE::NiTransform& a_transform, std::array<float, 4>* a_out)
		{
			const auto zero = a_transform * RE::NiPoint3{ 0.0f, 0.0f, 0.0f };
			const auto x = a_transform * RE::NiPoint3{ 1.0f, 0.0f, 0.0f } - zero;
			const auto y = a_transform * RE::NiPoint3{ 0.0f, 1.0f, 0.0f } - zero;
			const auto z = a_transform * RE::NiPoint3{ 0.0f, 0.0f, 1.0f } - zero;
			a_out[0] = { x.x, y.x, z.x, zero.x };
			a_out[1] = { x.y, y.y, z.y, zero.y };
			a_out[2] = { x.z, y.z, z.z, zero.z };
		}

		class Studio
		{
		public:
			Studio(Result& a_result, const OnMainThread& a_main) :
				result(a_result), main(a_main)
			{
				const auto data = RE::BSGraphics::GetRendererData();
				device = data ? reinterpret_cast<ID3D11Device*>(data->device) : nullptr;
				context = data ? reinterpret_cast<ID3D11DeviceContext*>(data->context) : nullptr;
			}

			bool Ready()
			{
				if (!device || !context) {
					return Fail("the game has no graphics device");
				}
				if (device->GetCreationFlags() & D3D11_CREATE_DEVICE_SINGLETHREADED) {
					return Fail("the graphics device allows only one thread");
				}
				const auto pixelCode = Compile("PS", "ps_5_0", 0);
				if (!pixelCode || !Good(device->CreatePixelShader(pixelCode->GetBufferPointer(), pixelCode->GetBufferSize(), nullptr, &pixelShader))) {
					return Fail("the pixel shader can't be made");
				}

				D3D11_SAMPLER_DESC sampling{};
				sampling.Filter = D3D11_FILTER_ANISOTROPIC;
				sampling.MaxAnisotropy = 8;
				sampling.AddressU = sampling.AddressV = sampling.AddressW = D3D11_TEXTURE_ADDRESS_WRAP;
				sampling.ComparisonFunc = D3D11_COMPARISON_NEVER;
				sampling.MaxLOD = D3D11_FLOAT32_MAX;
				auto good = Good(device->CreateSamplerState(&sampling, &samplers[0]));
				sampling.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
				sampling.AddressU = sampling.AddressV = sampling.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
				good = good && Good(device->CreateSamplerState(&sampling, &samplers[1]));

				D3D11_RASTERIZER_DESC raster{};
				raster.FillMode = D3D11_FILL_SOLID;
				raster.CullMode = D3D11_CULL_NONE;
				raster.DepthClipEnable = FALSE;  // the bounds in the files can be wrong, and nothing should be cut off for it
				raster.MultisampleEnable = TRUE;
				good = good && Good(device->CreateRasterizerState(&raster, &rasterizer));

				D3D11_DEPTH_STENCIL_DESC depth{};
				depth.DepthEnable = TRUE;
				depth.DepthWriteMask = D3D11_DEPTH_WRITE_MASK_ALL;
				depth.DepthFunc = D3D11_COMPARISON_LESS_EQUAL;
				good = good && Good(device->CreateDepthStencilState(&depth, &depthWrites));
				depth.DepthWriteMask = D3D11_DEPTH_WRITE_MASK_ZERO;
				good = good && Good(device->CreateDepthStencilState(&depth, &depthReads));

				for (const auto kind : { Blend::Solid, Blend::Glass, Blend::Light }) {
					D3D11_BLEND_DESC blend{};
					auto&            target = blend.RenderTarget[0];
					target.BlendEnable = TRUE;
					target.SrcBlend = kind == Blend::Solid ? D3D11_BLEND_ONE : D3D11_BLEND_SRC_ALPHA;
					target.DestBlend = kind == Blend::Solid ? D3D11_BLEND_ZERO : kind == Blend::Glass ? D3D11_BLEND_INV_SRC_ALPHA : D3D11_BLEND_ONE;
					target.BlendOp = D3D11_BLEND_OP_ADD;
					// The alpha of the picture says where the model is, not how clear it is.
					target.SrcBlendAlpha = D3D11_BLEND_ONE;
					target.DestBlendAlpha = D3D11_BLEND_ONE;
					target.BlendOpAlpha = D3D11_BLEND_OP_MAX;
					target.RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL;
					good = good && Good(device->CreateBlendState(&blend, &blends[static_cast<std::size_t>(kind)]));
				}
				return good || Fail("the graphics card refused the settings");
			}

			// Takes what is needed to draw the models from the game's objects. Nothing else may use them.
			bool Gather(std::span<const RE::NiPointer<RE::NiAVObject>> a_models)
			{
				if (!Load(a_models)) {
					return false;
				}
				for (const auto& model : a_models) {
					Collect(*model, false);
				}
				if (!Sharpen(a_models, false)) {  // the picture keeps what it took
					return false;
				}
				if (meshes.empty()) {
					return result.error.empty() && Fail("the model has nothing to draw");
				}
				std::ranges::stable_sort(meshes, {}, [](const Mesh& a_mesh) { return a_mesh.blend != Blend::Solid; });
				return result.error.empty();
			}

			bool Render(const Order::Request& a_request, Pixels& a_out)
			{
				std::vector<Camera> cameras;
				for (const auto& view : a_request.views) {
					cameras.push_back(CameraOf(view));
				}
				if (!Fit(cameras)) {
					return false;
				}

				// Long things such as guns go below each other, and tall ones such as people beside each other.
				float widest = 0.0f, across = 0.0f, tall = 0.0f;
				for (const auto& camera : cameras) {
					widest = std::max(widest, camera.across);
					across += camera.across;
					tall += camera.tall;
				}
				const bool beside = tall > across;
				const auto margins = static_cast<float>(2 * MARGIN * (beside ? cameras.size() : 1));
				const auto scale = a_request.scale > 0.0f ? a_request.scale : std::max(static_cast<float>(a_request.width) - margins, 32.0f) / (beside ? across : widest);
				if (!(across * scale < LARGEST * cameras.size()) || !(tall * scale < LARGEST * cameras.size())) {
					return Fail("the picture would be too large; use a smaller scale or width");
				}
				std::uint32_t     width = 0, height = 0;
				std::vector<Rect> places;
				for (auto& camera : cameras) {
					Rect place{ 0, 0, static_cast<std::uint32_t>(std::ceil(camera.across * scale)) + 2 * MARGIN, static_cast<std::uint32_t>(std::ceil(camera.tall * scale)) + 2 * MARGIN };
					camera.across = static_cast<float>(place.width) / scale;
					camera.tall = static_cast<float>(place.height) / scale;
					(beside ? place.x : place.y) = beside ? width : height;
					width = beside ? width + place.width : std::max(width, place.width);
					height = beside ? std::max(height, place.height) : height + place.height;
					places.push_back(place);
				}
				if (width > LARGEST || height > LARGEST) {
					return Fail("the picture would be too large; use a smaller scale or width, or fewer views");
				}
				for (auto& place : places) {
					(beside ? place.y : place.x) = beside ? (height - place.height) / 2 : (width - place.width) / 2;
				}
				if (!Shoot(cameras, places, width, height, SAMPLES, a_out)) {
					return false;
				}

				result.width = width;
				result.height = height;
				result.scale = scale;
				for (std::size_t i = 0; i < places.size(); ++i) {
					const auto found = Covered(a_out, places[i]);
					result.tiles.push_back({ a_request.views[i].name, found.x, found.y, found.width, found.height, static_cast<float>(found.width) / scale, static_cast<float>(found.height) / scale });
				}
				return true;
			}

		private:
			bool Fail(std::string a_why)
			{
				if (result.error.empty()) {
					result.error = std::move(a_why);
				}
				return false;
			}

			bool Good(HRESULT a_result)
			{
				if (FAILED(a_result)) {
					REX::WARN("render: the graphics card says {:08X}", static_cast<std::uint32_t>(a_result));
				}
				return SUCCEEDED(a_result);
			}

			bool OnMain(const std::function<void()>& a_work)
			{
				auto why = main([&]() {
					const auto start = std::chrono::steady_clock::now();
					a_work();
					const auto took = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
					result.mainThread += took;
					result.longest = std::max(result.longest, took);
				});
				return why.empty() || Fail(std::move(why));
			}

			ComPtr<ID3DBlob> Compile(const char* a_entry, const char* a_target, std::uint32_t a_flags)
			{
				using compile_t = HRESULT(WINAPI*)(LPCVOID, SIZE_T, LPCSTR, const D3D_SHADER_MACRO*, ID3DInclude*, LPCSTR, LPCSTR, UINT, UINT, ID3DBlob**, ID3DBlob**);
				static const auto library = LoadLibraryW(L"d3dcompiler_47.dll");
				static const auto compile = library ? reinterpret_cast<compile_t>(reinterpret_cast<void*>(GetProcAddress(library, "D3DCompile"))) : nullptr;

				std::vector<D3D_SHADER_MACRO> defines;
				for (const auto& [flag, name] : { std::pair{ Vertex::VF_UV, "HAS_UV" }, std::pair{ Vertex::VF_NORMAL, "HAS_NORMAL" }, std::pair{ Vertex::VF_TANGENT, "HAS_TANGENT" },
						 std::pair{ Vertex::VF_COLORS, "HAS_COLOR" }, std::pair{ Vertex::VF_SKINNED, "HAS_SKIN" } }) {
					if (a_flags & flag) {
						defines.push_back({ name, "1" });
					}
				}
				defines.push_back({ nullptr, nullptr });

				ComPtr<ID3DBlob> code, errors;
				if (!compile) {
					REX::WARN("render: d3dcompiler_47.dll is missing");
				} else if (FAILED(compile(SHADER.data(), SHADER.size(), nullptr, defines.data(), nullptr, a_entry, a_target, 0, 0, &code, &errors))) {
					REX::WARN("render: {}", errors ? static_cast<const char*>(errors->GetBufferPointer()) : "the shader doesn't compile");
					code.Reset();
				}
				return code;
			}

			// One vertex shader for each way in which the game lays out its vertices.
			const Program* ProgramFor(RE::BSGraphics::VertexDesc a_desc)
			{
				const auto known = programs.find(a_desc.desc);
				if (known != programs.end()) {
					return known->second.shader ? &known->second : nullptr;
				}
				auto&      program = programs[a_desc.desc];
				const auto flags = static_cast<std::uint32_t>(a_desc.desc >> 44);
				const auto code = Compile("VS", "vs_5_0", flags);
				if (!code) {
					return nullptr;
				}
				std::vector<D3D11_INPUT_ELEMENT_DESC> elements;
				const auto                            add = [&](const char* a_name, DXGI_FORMAT a_format, UINT a_offset) {
                    elements.push_back({ a_name, 0, a_format, 0, a_offset, D3D11_INPUT_PER_VERTEX_DATA, 0 });
				};
				add("POSITION", flags & Vertex::VF_FULLPREC ? DXGI_FORMAT_R32G32B32A32_FLOAT : DXGI_FORMAT_R16G16B16A16_FLOAT, 0);
				if (flags & Vertex::VF_UV) {
					add("TEXCOORD", DXGI_FORMAT_R16G16_FLOAT, a_desc.GetAttributeOffset(Vertex::VA_TEXCOORD0));
				}
				if (flags & Vertex::VF_NORMAL) {
					add("NORMAL", DXGI_FORMAT_R8G8B8A8_UNORM, a_desc.GetAttributeOffset(Vertex::VA_NORMAL));
				}
				if (flags & Vertex::VF_TANGENT) {
					add("TANGENT", DXGI_FORMAT_R8G8B8A8_UNORM, a_desc.GetAttributeOffset(Vertex::VA_BINORMAL));
				}
				if (flags & Vertex::VF_COLORS) {
					add("COLOR", DXGI_FORMAT_R8G8B8A8_UNORM, a_desc.GetAttributeOffset(Vertex::VA_COLOR));
				}
				if (flags & Vertex::VF_SKINNED) {
					const auto offset = a_desc.GetAttributeOffset(Vertex::VA_SKINNING);
					add("BLENDWEIGHT", DXGI_FORMAT_R16G16B16A16_FLOAT, offset);
					add("BLENDINDICES", DXGI_FORMAT_R8G8B8A8_UINT, offset + 8);
				}
				if (!Good(device->CreateInputLayout(elements.data(), static_cast<UINT>(elements.size()), code->GetBufferPointer(), code->GetBufferSize(), &program.layout)) ||
					!Good(device->CreateVertexShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &program.shader))) {
					program = {};
					return nullptr;
				}
				return &program;
			}

			ComPtr<ID3D11Buffer> Constants(const void* a_data, std::size_t a_size)
			{
				D3D11_BUFFER_DESC desc{};
				desc.ByteWidth = static_cast<UINT>((a_size + 15) / 16 * 16);
				desc.Usage = D3D11_USAGE_IMMUTABLE;
				desc.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
				const D3D11_SUBRESOURCE_DATA initial{ a_data, 0, 0 };
				ComPtr<ID3D11Buffer>         buffer;
				if (!Good(device->CreateBuffer(&desc, &initial, &buffer))) {
					buffer.Reset();
				}
				return buffer;
			}

			template <class F>
			static void ForEachShape(RE::NiAVObject& a_object, const F& a_visit)
			{
				if (auto* const geometry = a_object.IsGeometry()) {
					if (auto* const shape = geometry->IsTriShape()) {
						a_visit(*shape);
					}
				} else if (auto* const node = a_object.IsNode()) {
					// size() counts the filled places, and the ones before the last may be empty.
					for (std::uint16_t i = 0; i < node->children.end_index(); ++i) {
						if (auto* const child = node->children[i].get()) {
							ForEachShape(*child, a_visit);
						}
					}
				}
			}

			static std::array<const RE::NiTexture*, 5> TexturesOf(const RE::BSTriShape& a_shape)
			{
				auto* const shader = static_cast<RE::BSShaderProperty*>(a_shape.properties[1].get());
				if (shader && shader->material && shader->material->GetType() == RE::BSShaderMaterial::Type::kLighting) {
					const auto& lighting = static_cast<const RE::BSLightingShaderMaterialBase&>(*shader->material);
					return { lighting.diffuseTexture.get(), lighting.normalTexture.get(), lighting.smoothnessSpecMaskTexture.get(), lighting.lookupTexture.get() };
				}
				if (shader && shader->material && shader->material->GetType() == RE::BSShaderMaterial::Type::kEffect) {
					return { static_cast<const RE::BSEffectShaderMaterial&>(*shader->material).baseTexture.get() };
				}
				return {};
			}

			// The game puts meshes on the graphics card when it first draws them, and textures when it gets to them.
			bool Load(std::span<const RE::NiPointer<RE::NiAVObject>> a_models)
			{
				const auto forEach = [&](const auto& a_visit) {
					for (const auto& model : a_models) {
						ForEachShape(*model, a_visit);
					}
				};
				using Upload = void(RE::BSGraphics::Buffer*, REX::W32::ID3D11DeviceContext*);
				static const REL::Relocation<Upload*> upload{ REL::ID(1071710) };
				if (!OnMain([&]() {
						const RendererLock lock;
						forEach([&](RE::BSTriShape& a_shape) {
							auto* const buffers = static_cast<RE::BSGraphics::TriShape*>(a_shape.rendererData);
							if (buffers && buffers->vertexBuffer && buffers->indexBuffer) {
								upload(buffers->vertexBuffer, RE::BSGraphics::GetRendererData()->context);
								upload(buffers->indexBuffer, RE::BSGraphics::GetRendererData()->context);
							}
						});
					})) {
					return false;
				}
				if (!Sharpen(a_models, true)) {
					return false;
				}
				// Some textures may have no larger level to get, so this ends when nothing has moved for a while.
				const auto start = std::chrono::steady_clock::now();
				auto       moved = start;
				for (auto now = start; now < start + 5s && now < moved + 1s; now = std::chrono::steady_clock::now()) {
					bool sharp = true;
					forEach([&](RE::BSTriShape& a_shape) {
						for (const auto* const texture : TexturesOf(a_shape)) {
							if (texture && LevelOf(*texture) != 0) {
								sharp = false;
								if (LevelOf(*texture) < 0 || texture->flags & TEXTURE_MOVES) {
									moved = now;
								}
							}
						}
					});
					if (sharp) {
						break;
					}
					std::this_thread::sleep_for(50ms);
				}
				std::map<std::string, int> soft;
				forEach([&](RE::BSTriShape& a_shape) {
					for (const auto* const texture : TexturesOf(a_shape)) {
						if (texture && LevelOf(*texture) > 0) {
							soft[texture->name.c_str()] = LevelOf(*texture);
						}
					}
				});
				result.soft.assign(soft.begin(), soft.end());
				return true;
			}

			// The game leaves the largest levels of most textures out until it needs them. The preview in the inventory asks for
			// them with this function, and lets them go again when it closes.
			bool Sharpen(std::span<const RE::NiPointer<RE::NiAVObject>> a_models, bool a_sharp)
			{
				using Levels = void(RE::NiAVObject*, bool a_restore, bool a_wait);
				static const REL::Relocation<Levels*> levels{ REL::ID(1417022) };
				return OnMain([&]() {
					for (const auto& model : a_models) {
						levels(model.get(), !a_sharp, false);
					}
				});
			}

			// How many of the largest levels aren't loaded. -1: nothing is loaded yet.
			static int LevelOf(const RE::NiTexture& a_texture)
			{
				const auto* const loaded = a_texture.rendererTexture;
				return loaded && loaded->srView ? reinterpret_cast<const std::uint8_t*>(loaded)[0x3D] : -1;
			}

			void Collect(RE::NiAVObject& a_object, bool a_hidden)
			{
				const bool hidden = a_hidden || a_object.GetAppCulled();
				if (auto* const geometry = a_object.IsGeometry()) {
					auto* const shape = geometry->IsTriShape();
					Shape       out{ a_object.name.c_str(), shape ? shape->numTriangles : 0 };
					out.left = hidden ? "hidden" : !shape ? "not a mesh of triangles" : Take(*shape);
					result.shapes.push_back(std::move(out));
					return;
				}
				if (auto* const node = a_object.IsNode()) {
					// size() counts the filled places, and the ones before the last may be empty.
					for (std::uint16_t i = 0; i < node->children.end_index(); ++i) {
						if (auto* const child = node->children[i].get()) {
							Collect(*child, hidden);
						}
					}
				}
			}

			ComPtr<ID3D11ShaderResourceView> View(const RE::NiTexture* a_texture, bool* a_stored = nullptr)
			{
				ComPtr<ID3D11ShaderResourceView> view;
				if (!a_texture) {
					return view;
				}
				const auto raw = a_texture->rendererTexture ? reinterpret_cast<IUnknown*>(a_texture->rendererTexture->srView) : nullptr;
				if (!raw || FAILED(raw->QueryInterface(IID_PPV_ARGS(&view)))) {
					result.missing.emplace_back(a_texture->name.c_str());
					view.Reset();
					return view;
				}
				D3D11_SHADER_RESOURCE_VIEW_DESC desc{};
				view->GetDesc(&desc);
				if (desc.ViewDimension != D3D11_SRV_DIMENSION_TEXTURE2D) {
					view.Reset();
				} else if (a_stored) {
					switch (desc.Format) {
					case DXGI_FORMAT_R8G8B8A8_UNORM_SRGB:
					case DXGI_FORMAT_B8G8R8A8_UNORM_SRGB:
					case DXGI_FORMAT_B8G8R8X8_UNORM_SRGB:
					case DXGI_FORMAT_BC1_UNORM_SRGB:
					case DXGI_FORMAT_BC2_UNORM_SRGB:
					case DXGI_FORMAT_BC3_UNORM_SRGB:
					case DXGI_FORMAT_BC7_UNORM_SRGB:
						*a_stored = false;
						break;
					default:
						*a_stored = true;
						break;
					}
				}
				return view;
			}

			// Returns why the mesh can't be drawn, or nothing.
			std::string Take(RE::BSTriShape& a_shape)
			{
				auto* const shader = static_cast<RE::BSShaderProperty*>(a_shape.properties[1].get());
				auto* const buffers = static_cast<RE::BSGraphics::TriShape*>(a_shape.rendererData);
				if (a_shape.type == std::to_underlying(RE::BSGeometry::Type::kDynamicTriShape)) {
					return "a face or hair, which this can't draw";
				}
				if (!shader || !shader->material) {
					return "no material";
				}
				if (!buffers || !buffers->vertexBuffer || !buffers->indexBuffer || !buffers->vertexBuffer->buffer || !buffers->indexBuffer->buffer || a_shape.numTriangles == 0) {
					return "no triangles on the graphics card";
				}

				Mesh mesh;
				auto desc = buffers->vertexDesc;
				// Without bones, the game's skinning data has no use.
				auto* const skin = a_shape.skinInstance.get();
				if (!skin) {
					desc.ClearFlag(Vertex::VF_SKINNED);
				}
				mesh.vertices = reinterpret_cast<ID3D11Buffer*>(buffers->vertexBuffer->buffer);
				mesh.indices = reinterpret_cast<ID3D11Buffer*>(buffers->indexBuffer->buffer);
				mesh.vertexStart = buffers->vertexBuffer->dataOffset;
				mesh.indexStart = buffers->indexBuffer->dataOffset;
				mesh.stride = desc.GetSize();
				mesh.count = a_shape.numTriangles * 3;
				mesh.program = ProgramFor(desc);
				mesh.middle = a_shape.worldBound.center;
				if (!mesh.program) {
					return "no shader for its kind of vertices";
				}

				MeshSettings settings{};
				Rows(a_shape.world, settings.world);
				auto&      material = *shader->material;
				const auto type = material.GetType();
				settings.uv = { material.texCoordOffset[0].x, material.texCoordOffset[0].y, material.texCoordScale[0].x, material.texCoordScale[0].y };
				settings.tint = { 1.0f, 1.0f, 1.0f, shader->alpha };
				bool colorStored = true, paletteStored = true;
				if (type == RE::BSShaderMaterial::Type::kLighting) {
					const auto& lighting = static_cast<const RE::BSLightingShaderMaterialBase&>(material);
					mesh.textures[0] = View(lighting.diffuseTexture.get(), &colorStored);
					mesh.textures[1] = View(lighting.normalTexture.get());
					mesh.textures[2] = View(lighting.smoothnessSpecMaskTexture.get());
					if (shader->flags.any(Flag::kGrayscaleToPaletteColor)) {
						mesh.textures[3] = View(lighting.lookupTexture.get(), &paletteStored);
					}
					// Many materials switch gloss off and still name a full strength for it.
					const auto strength = shader->flags.any(Flag::kSpecular) ? lighting.specularColorScale : 0.0f;
					settings.tint[3] *= lighting.materialAlpha;
					settings.specular = { lighting.specularColor.r * strength, lighting.specularColor.g * strength, lighting.specularColor.b * strength, lighting.smoothness };
					settings.options[1] = lighting.lookupScale;
				} else if (type == RE::BSShaderMaterial::Type::kEffect) {
					const auto& effect = static_cast<const RE::BSEffectShaderMaterial&>(material);
					mesh.textures[0] = View(effect.baseTexture.get(), &colorStored);
					settings.tint = { effect.baseColor.r * effect.baseColorScale, effect.baseColor.g * effect.baseColorScale, effect.baseColor.b * effect.baseColorScale, shader->alpha * effect.baseColor.a };
					settings.options[3] = 1.0f;
				} else {
					return "its material is neither a surface nor an effect";
				}
				for (std::size_t i = 0; i < mesh.textures.size(); ++i) {
					settings.has[i] = mesh.textures[i] ? 1.0f : 0.0f;
				}
				settings.stored = { colorStored ? 1.0f : 0.0f, paletteStored ? 1.0f : 0.0f, shader->flags.any(Flag::kVertexColors) ? 1.0f : 0.0f, shader->flags.any(Flag::kVertexAlpha) ? 1.0f : 0.0f };

				if (const auto* const alpha = a_shape.GetAlphaProperty()) {
					if (alpha->GetAlphaTesting()) {
						settings.options[0] = static_cast<float>(static_cast<std::uint8_t>(alpha->alphaTestRef)) / 255.0f;
					}
					if (alpha->GetAlphaBlending()) {
						mesh.blend = alpha->IsSrcAlphaAdditive() ? Blend::Light : Blend::Glass;
					}
				}
				if (shader->flags.any(Flag::kDecal, Flag::kDynamicDecal)) {
					settings.options[2] = 0.0005f;
				}

				if (skin) {
					const auto count = std::min<std::uint32_t>(skin->rawBones.size(), skin->boneData ? skin->boneData->boneTransforms.size() : 0);
					if (count == 0 || count > MOST_BONES) {
						return "it has " + std::to_string(count) + " bones";
					}
					std::vector<std::array<float, 4>> bones(MOST_BONES * 3);
					for (std::uint32_t i = 0; i < count; ++i) {
						if (!skin->rawBones[i]) {
							return "a bone is missing";
						}
						Rows(*skin->rawBones[i] * skin->boneData->boneTransforms[i].transform, bones.data() + i * 3);
					}
					mesh.bones = Constants(bones.data(), bones.size() * sizeof(bones[0]));
				}
				mesh.settings = Constants(&settings, sizeof(settings));
				if (!mesh.settings || (skin && !mesh.bones)) {
					return "the graphics card refused";
				}
				meshes.push_back(std::move(mesh));

				const auto reach = a_shape.worldBound.fRadius;
				if (std::isfinite(reach)) {
					radius = std::max(radius, a_shape.worldBound.center.Length() + reach);
				}
				return {};
			}

			static Camera CameraOf(const Order::View& a_view)
			{
				constexpr auto TO_RADIANS = std::numbers::pi_v<float> / 180.0f;
				const auto     around = a_view.around * TO_RADIANS, above = a_view.above * TO_RADIANS;
				Camera         out;
				out.viewer = { std::cos(above) * std::cos(around), std::cos(above) * std::sin(around), std::sin(above) };
				out.right = { -std::sin(around), std::cos(around), 0.0f };
				out.top = { -std::sin(above) * std::cos(around), -std::sin(above) * std::sin(around), std::cos(above) };
				return out;
			}

			// Finds out how much room the model takes in each view, by drawing it small. The bounds in the files are often wrong.
			bool Fit(std::vector<Camera>& a_cameras)
			{
				auto reach = std::clamp(radius, 1.0f, 100000.0f);
				for (int attempt = 0; attempt < 6; ++attempt) {
					std::vector<Rect> places;
					for (std::size_t i = 0; i < a_cameras.size(); ++i) {
						auto& camera = a_cameras[i];
						camera.x = camera.y = 0.0f;
						camera.across = camera.tall = reach * 2.0f;
						camera.near_ = std::max(reach, radius);
						camera.deep = camera.near_ * 2.0f;
						places.push_back({ static_cast<std::uint32_t>(i) * MEASURE, 0, MEASURE, MEASURE });
					}
					Pixels pixels;
					if (!Shoot(a_cameras, places, MEASURE * static_cast<std::uint32_t>(places.size()), MEASURE, 1, pixels)) {
						return false;
					}
					bool        cut = false, empty = false;
					std::uint32_t largest = 0;
					std::vector<Rect> found;
					for (const auto& place : places) {
						const auto rect = Covered(pixels, place);
						empty = empty || rect.width == 0;
						cut = cut || (rect.width > 0 && (rect.x == place.x || rect.y == 0 || rect.x + rect.width == place.x + MEASURE || rect.y + rect.height == MEASURE));
						largest = std::max({ largest, rect.width, rect.height });
						found.push_back(rect);
					}
					if (cut) {
						reach *= 4.0f;
						continue;
					}
					if (largest == 0) {
						return Fail("nothing of the model can be seen");
					}
					// Once more if the model is a small spot, because a pixel is then a large part of it.
					if (largest < MEASURE / 6 && attempt < 5) {
						float farthest = 0.0f;
						for (std::size_t i = 0; i < found.size(); ++i) {
							const auto corner = [&](std::uint32_t a_edge, std::uint32_t a_start) { return std::abs((static_cast<float>(a_edge) - static_cast<float>(a_start)) / MEASURE - 0.5f) * reach * 2.0f; };
							farthest = std::max({ farthest, corner(found[i].x, places[i].x), corner(found[i].x + found[i].width, places[i].x), corner(found[i].y, 0), corner(found[i].y + found[i].height, 0) });
						}
						const auto next = std::max(farthest * 1.8f, 0.5f);
						if (next < reach * 0.5f) {
							reach = next;
							continue;
						}
					}
					const auto unit = reach * 2.0f / MEASURE;
					for (std::size_t i = 0; i < found.size(); ++i) {
						const auto& rect = found[i];
						auto&       camera = a_cameras[i];
						camera.x = (static_cast<float>(rect.x - places[i].x) + static_cast<float>(rect.width) / 2.0f) * unit - reach;
						camera.y = reach - (static_cast<float>(rect.y) + static_cast<float>(rect.height) / 2.0f) * unit;
						camera.across = (static_cast<float>(rect.width) + 1.0f) * unit;
						camera.tall = (static_cast<float>(rect.height) + 1.0f) * unit;
					}
					if (empty) {
						return Fail("nothing of the model can be seen from one of the sides");
					}
					return true;
				}
				return Fail("the model has no end");
			}

			static Rect Covered(const Pixels& a_pixels, const Rect& a_place)
			{
				std::uint32_t left = a_place.width, right = 0, top = a_place.height, bottom = 0;
				for (std::uint32_t y = 0; y < a_place.height; ++y) {
					const auto* line = a_pixels.data.data() + (std::size_t{ a_place.y + y } * a_pixels.width + a_place.x) * 4;
					for (std::uint32_t x = 0; x < a_place.width; ++x) {
						if (line[x * 4 + 3] > 8) {
							left = std::min(left, x);
							right = std::max(right, x + 1);
							top = std::min(top, y);
							bottom = y + 1;
						}
					}
				}
				return right > left ? Rect{ a_place.x + left, a_place.y + top, right - left, bottom - top } : Rect{ a_place.x, a_place.y, 0, 0 };
			}

			bool Shoot(const std::vector<Camera>& a_cameras, const std::vector<Rect>& a_places, std::uint32_t a_width, std::uint32_t a_height, UINT a_samples, Pixels& a_out)
			{
				D3D11_TEXTURE2D_DESC desc{};
				desc.Width = a_width;
				desc.Height = a_height;
				desc.MipLevels = 1;
				desc.ArraySize = 1;
				desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
				desc.SampleDesc.Count = a_samples;
				desc.BindFlags = D3D11_BIND_RENDER_TARGET;
				ComPtr<ID3D11Texture2D>        target, flat, depth, copy;
				ComPtr<ID3D11RenderTargetView> targetView;
				ComPtr<ID3D11DepthStencilView> depthView;
				ComPtr<ID3D11DeviceContext>    recorder;
				bool                           good = Good(device->CreateTexture2D(&desc, nullptr, &target)) && Good(device->CreateRenderTargetView(target.Get(), nullptr, &targetView));
				desc.Format = DXGI_FORMAT_D32_FLOAT;
				desc.BindFlags = D3D11_BIND_DEPTH_STENCIL;
				good = good && Good(device->CreateTexture2D(&desc, nullptr, &depth)) && Good(device->CreateDepthStencilView(depth.Get(), nullptr, &depthView));
				desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
				desc.SampleDesc.Count = 1;
				desc.BindFlags = D3D11_BIND_RENDER_TARGET;
				good = good && Good(device->CreateTexture2D(&desc, nullptr, &flat));
				desc.BindFlags = 0;
				desc.Usage = D3D11_USAGE_STAGING;
				desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
				good = good && Good(device->CreateTexture2D(&desc, nullptr, &copy)) && Good(device->CreateDeferredContext(0, &recorder));
				if (!good) {
					return Fail("the graphics card refused a picture of this size");
				}

				// Recorded on a context of its own, so the game's settings are only touched, and put back, in one call.
				const std::array<float, 4> background{ 0.55f, 0.57f, 0.6f, 0.0f };
				recorder->ClearRenderTargetView(targetView.Get(), background.data());
				recorder->ClearDepthStencilView(depthView.Get(), D3D11_CLEAR_DEPTH, 1.0f, 0);
				recorder->OMSetRenderTargets(1, targetView.GetAddressOf(), depthView.Get());
				recorder->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
				recorder->RSSetState(rasterizer.Get());
				recorder->PSSetShader(pixelShader.Get(), nullptr, 0);
				const std::array<ID3D11SamplerState*, 2> sampling{ samplers[0].Get(), samplers[1].Get() };
				recorder->PSSetSamplers(0, 2, sampling.data());
				for (std::size_t i = 0; i < a_cameras.size(); ++i) {
					const auto&          camera = a_cameras[i];
					const auto&          place = a_places[i];
					const D3D11_VIEWPORT viewport{ static_cast<float>(place.x), static_cast<float>(place.y), static_cast<float>(place.width), static_cast<float>(place.height), 0.0f, 1.0f };
					recorder->RSSetViewports(1, &viewport);

					Scene scene{};
					scene.toScreen[0] = Row(camera.right * (2.0f / camera.across), -camera.x * 2.0f / camera.across);
					scene.toScreen[1] = Row(camera.top * (2.0f / camera.tall), -camera.y * 2.0f / camera.tall);
					scene.toScreen[2] = Row(camera.viewer * (-1.0f / camera.deep), camera.near_ / camera.deep);
					scene.toRight = Row(camera.right, 0.0f);
					scene.toTop = Row(camera.top, 0.0f);
					scene.toViewer = Row(camera.viewer, 0.0f);
					const auto constants = Constants(&scene, sizeof(scene));
					if (!constants) {
						return Fail("the graphics card refused the camera");
					}

					// The clear ones come last, from back to front.
					std::vector<const Mesh*> order;
					for (const auto& mesh : meshes) {
						order.push_back(&mesh);
					}
					std::ranges::stable_sort(order, {}, [&](const Mesh* a_mesh) {
						return std::pair{ a_mesh->blend != Blend::Solid, a_mesh->blend != Blend::Solid ? a_mesh->middle.Dot(camera.viewer) : 0.0f };
					});
					for (const auto* const mesh : order) {
						const std::array<ID3D11Buffer*, 3>        buffers{ constants.Get(), mesh->settings.Get(), mesh->bones.Get() };
						std::array<ID3D11ShaderResourceView*, 4> views{};
						std::ranges::transform(mesh->textures, views.begin(), [](const auto& a_view) { return a_view.Get(); });
						recorder->IASetInputLayout(mesh->program->layout.Get());
						recorder->IASetVertexBuffers(0, 1, mesh->vertices.GetAddressOf(), &mesh->stride, &mesh->vertexStart);
						recorder->IASetIndexBuffer(mesh->indices.Get(), DXGI_FORMAT_R16_UINT, mesh->indexStart);
						recorder->VSSetShader(mesh->program->shader.Get(), nullptr, 0);
						recorder->VSSetConstantBuffers(0, 3, buffers.data());
						recorder->PSSetConstantBuffers(0, 2, buffers.data());
						recorder->PSSetShaderResources(0, 4, views.data());
						recorder->OMSetBlendState(blends[static_cast<std::size_t>(mesh->blend)].Get(), nullptr, 0xFFFFFFFF);
						recorder->OMSetDepthStencilState((mesh->blend == Blend::Solid ? depthWrites : depthReads).Get(), 0);
						recorder->DrawIndexed(mesh->count, 0, 0);
					}
				}
				if (a_samples > 1) {
					recorder->ResolveSubresource(flat.Get(), 0, target.Get(), 0, DXGI_FORMAT_R8G8B8A8_UNORM);
					recorder->CopyResource(copy.Get(), flat.Get());
				} else {
					recorder->CopyResource(copy.Get(), target.Get());
				}
				ComPtr<ID3D11CommandList> commands;
				if (!Good(recorder->FinishCommandList(FALSE, &commands))) {
					return Fail("the drawing can't be recorded");
				}

				if (!OnMain([&]() {
						const RendererLock lock;
						context->ExecuteCommandList(commands.Get(), TRUE);
						context->Flush();
					})) {
					return false;
				}

				// The game doesn't wait for the graphics card: this looks again in a later frame until the picture is there.
				D3D11_MAPPED_SUBRESOURCE mapped{};
				HRESULT                  state = DXGI_ERROR_WAS_STILL_DRAWING;
				const auto               deadline = std::chrono::steady_clock::now() + 10s;
				while (state == DXGI_ERROR_WAS_STILL_DRAWING) {
					if (std::chrono::steady_clock::now() > deadline) {
						return Fail("the graphics card took more than 10 s");
					}
					std::this_thread::sleep_for(5ms);
					if (!OnMain([&]() {
							const RendererLock lock;
							state = context->Map(copy.Get(), 0, D3D11_MAP_READ, D3D11_MAP_FLAG_DO_NOT_WAIT, &mapped);
						})) {
						return false;
					}
				}
				if (!Good(state)) {
					return Fail("the picture can't be read back");
				}
				const auto line = std::size_t{ a_width } * 4;
				a_out.width = a_width;
				a_out.height = a_height;
				a_out.data.resize(line * a_height);
				for (std::uint32_t y = 0; y < a_height; ++y) {
					std::memcpy(a_out.data.data() + y * line, static_cast<const std::uint8_t*>(mapped.pData) + std::size_t{ y } * mapped.RowPitch, line);
				}
				return OnMain([&]() {
					const RendererLock lock;
					context->Unmap(copy.Get(), 0);
				});
			}

			Result&                                  result;
			const OnMainThread&                      main;
			ID3D11Device*                            device{ nullptr };
			ID3D11DeviceContext*                     context{ nullptr };
			ComPtr<ID3D11PixelShader>                pixelShader;
			std::array<ComPtr<ID3D11SamplerState>, 2> samplers;
			ComPtr<ID3D11RasterizerState>            rasterizer;
			ComPtr<ID3D11DepthStencilState>          depthWrites, depthReads;
			std::array<ComPtr<ID3D11BlendState>, 3>  blends;
			std::map<std::uint64_t, Program>         programs;
			std::vector<Mesh>                        meshes;
			float                                    radius{ 0.0f };
		};

		bool Save(const Pixels& a_pixels, const std::filesystem::path& a_file)
		{
			std::vector<std::uint8_t> colors(std::size_t{ a_pixels.width } * a_pixels.height * 3);
			for (std::size_t i = 0; i < colors.size() / 3; ++i) {
				colors[i * 3 + 0] = a_pixels.data[i * 4 + 2];
				colors[i * 3 + 1] = a_pixels.data[i * 4 + 1];
				colors[i * 3 + 2] = a_pixels.data[i * 4 + 0];
			}
			const auto encode = [&]() {
				ComPtr<IWICImagingFactory>    factory;
				ComPtr<IWICStream>            stream;
				ComPtr<IWICBitmapEncoder>     encoder;
				ComPtr<IWICBitmapFrameEncode> frame;
				auto                          format = GUID_WICPixelFormat24bppBGR;
				return SUCCEEDED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory))) &&
				       SUCCEEDED(factory->CreateStream(&stream)) &&
				       SUCCEEDED(stream->InitializeFromFilename(a_file.c_str(), GENERIC_WRITE)) &&
				       SUCCEEDED(factory->CreateEncoder(GUID_ContainerFormatPng, nullptr, &encoder)) &&
				       SUCCEEDED(encoder->Initialize(stream.Get(), WICBitmapEncoderNoCache)) &&
				       SUCCEEDED(encoder->CreateNewFrame(&frame, nullptr)) &&
				       SUCCEEDED(frame->Initialize(nullptr)) &&
				       SUCCEEDED(frame->SetSize(a_pixels.width, a_pixels.height)) &&
				       SUCCEEDED(frame->SetPixelFormat(&format)) && format == GUID_WICPixelFormat24bppBGR &&
				       SUCCEEDED(frame->WritePixels(a_pixels.height, a_pixels.width * 3, static_cast<UINT>(colors.size()), colors.data())) &&
				       SUCCEEDED(frame->Commit()) &&
				       SUCCEEDED(encoder->Commit());
			};
			const auto ready = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
			const bool saved = encode();
			if (SUCCEEDED(ready)) {
				CoUninitialize();
			}
			return saved;
		}
	}

	Result Models(std::span<const RE::NiPointer<RE::NiAVObject>> a_models, const Order::Request& a_request, const std::filesystem::path& a_file, const OnMainThread& a_main)
	{
		Result result;
		Pixels pixels;
		Studio studio(result, a_main);
		if (studio.Ready() && studio.Gather(a_models) && studio.Render(a_request, pixels) && !Save(pixels, a_file)) {
			result.error = "the picture can't be saved";
		}
		return result;
	}
}
