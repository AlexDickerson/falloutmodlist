#include "GameModel.h"

#include "Models.h"

#include <DirectXPackedVector.h>

namespace GameModel
{
	namespace
	{
		using Vertex = RE::BSGraphics::Vertex;

		// The corners of a sphere's box, for shapes whose points can't be read.
		void AddSphere(Box& a_box, const RE::NiTransform& a_to, const RE::NiBound& a_bound)
		{
			for (int corner = 0; corner < 8; ++corner) {
				const auto side = [&](int a_bit) { return corner & a_bit ? a_bound.fRadius : -a_bound.fRadius; };
				a_box.Add(a_to * (a_bound.center + RE::NiPoint3{ side(1), side(2), side(4) }));
			}
		}
	}

	std::vector<RE::NiPoint3> Points(RE::BSTriShape& a_shape)
	{
		std::vector<RE::NiPoint3> out;
		auto* const buffers = static_cast<RE::BSGraphics::TriShape*>(a_shape.rendererData);
		const auto* data = buffers && buffers->vertexBuffer ? static_cast<const std::uint8_t*>(buffers->vertexBuffer->data) : nullptr;
		if (!data || a_shape.skinInstance || a_shape.type == std::to_underlying(RE::BSGeometry::Type::kDynamicTriShape)) {
			return out;
		}
		const auto& bound = a_shape.modelBound;
		auto        desc = buffers->vertexDesc;
		const auto  stride = desc.GetSize();
		const bool  full = desc.HasFlag(Vertex::VF_FULLPREC);
		if (stride < (full ? 12u : 6u)) {
			return out;
		}
		out.reserve(a_shape.numVertices);
		for (std::uint32_t i = 0; i < a_shape.numVertices; ++i) {
			RE::NiPoint3 point;
			if (full) {
				std::memcpy(&point, data + i * stride, sizeof(point));
			} else {
				std::array<std::uint16_t, 3> half;
				std::memcpy(half.data(), data + i * stride, sizeof(half));
				point = { DirectX::PackedVector::XMConvertHalfToFloat(half[0]), DirectX::PackedVector::XMConvertHalfToFloat(half[1]), DirectX::PackedVector::XMConvertHalfToFloat(half[2]) };
			}
			const auto from = point - bound.center;
			// Not true either for what isn't a number.
			if (!(std::sqrt(from.x * from.x + from.y * from.y + from.z * from.z) <= bound.fRadius * 1.1f + 0.1f)) {
				return {};
			}
			out.push_back(point);
		}
		return out;
	}

	namespace
	{
		void AddShape(Box& a_box, const RE::NiTransform& a_to, RE::BSTriShape& a_shape)
		{
			const auto points = Points(a_shape);
			for (const auto& point : points) {
				a_box.Add(a_to * point);
			}
			if (points.empty()) {
				AddSphere(a_box, a_to, a_shape.modelBound);
			}
		}
	}

	bool Solid(const RE::BSTriShape& a_shape)
	{
		const auto* const shader = a_shape.properties[1].get();
		return a_shape.numVertices > 0 && a_shape.modelBound.fRadius > 0 && !(shader && std::string_view{ shader->GetRTTI()->name }.starts_with("BSEffect"));
	}

	void SeeThrough(std::set<const RE::BSTriShape*>& a_out, RE::NiAVObject& a_object)
	{
		if (a_object.GetAppCulled()) {
			return;
		}
		if (auto* const shape = a_object.IsTriShape()) {
			const auto* const cut = shape->GetAlphaProperty();
			const auto* const shader = static_cast<const RE::BSShaderProperty*>(shape->properties[1].get());
			if (!cut || !cut->GetAlphaTesting() || !shader || !shader->material || std::string_view{ shader->GetRTTI()->name } != "BSLightingShaderProperty") {
				return;
			}
			const auto* const texture = static_cast<const RE::BSLightingShaderMaterialBase*>(shader->material)->diffuseTexture.get();
			if (texture && Models::SeeThrough(std::string{ texture->GetName() }, static_cast<std::uint8_t>(cut->alphaTestRef))) {
				a_out.insert(shape);
			}
		} else if (auto* const node = a_object.IsNode()) {
			for (const auto& child : node->GetChildren()) {
				if (child) {
					SeeThrough(a_out, *child);
				}
			}
		}
	}

	void Measure(Box& a_box, const RE::NiTransform& a_root, RE::NiAVObject& a_object)
	{
		if (a_object.GetAppCulled()) {
			return;
		}
		if (auto* const shape = a_object.IsTriShape()) {
			if (Solid(*shape)) {
				AddShape(a_box, a_root * shape->world, *shape);
			}
		} else if (auto* const node = a_object.IsNode()) {
			for (const auto& child : node->GetChildren()) {
				if (child) {
					Measure(a_box, a_root, *child);
				}
			}
		}
	}

	RE::NiMatrix3 Flat(const Box& a_box, bool a_muzzleLeft)
	{
		const auto        size = a_box.high - a_box.low;
		const std::array  e{ size.x, size.y, size.z };
		const std::size_t longest = e[0] >= e[1] && e[0] >= e[2] ? 0 : (e[1] >= e[2] ? 1 : 2);
		std::size_t       thinnest = e[0] <= e[1] && e[0] <= e[2] ? 0 : (e[1] <= e[2] ? 1 : 2);
		if (thinnest == longest) {
			thinnest = (longest + 1) % 3;
		}
		const float   way = a_muzzleLeft ? -1.0f : 1.0f;
		RE::NiMatrix3 turn = RE::NiMatrix3::ZERO;
		turn.entry[longest].x = way;
		turn.entry[thinnest].y = ((thinnest + 3 - longest) % 3 == 1 ? 1.0f : -1.0f) * way;  // never mirrored
		turn.entry[3 - longest - thinnest].z = 1.0f;
		return turn;
	}
}
