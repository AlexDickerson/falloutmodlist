#pragma once

#include "Stance.h"
#include <RE/H/hknpCharacterProxy.h>
#include <RE/H/hknpClosestHitCollector.h>
#include <RE/H/hknpClosestPointsQuery.h>
#include <RE/H/hknpWorld.h>

namespace Physics
{
	using Controller = RE::bhkCharacterController;
	using Proxy = RE::hknpCharacterProxy;
	using Shape = RE::hknpShape;
	using Collision = RE::bhkNPCollisionObject;

	// UNVERIFIED outside DebugRange. 0x517E67 calls this immediately before switching shapes.
	inline Controller* Get(RE::PlayerCharacter& p)
	{
		static REL::Relocation<Controller* (*)(RE::Actor*)> get{REL::Offset(0xD73A00)}; // UNVERIFIED controller lookup
		return get(&p);
	}

	inline Proxy* ProxyOf(Controller* c)
	{
		// The controller is the SECOND base of bhkCharProxyController. Rigid body controllers differ.
		static REL::Relocation<std::uintptr_t> table{REL::ID(155202)}; // UNVERIFIED on other races
		if (!c || *reinterpret_cast<std::uintptr_t*>(c) != table.address())
			return nullptr;
		return *reinterpret_cast<Proxy**>(reinterpret_cast<char*>(c) +
		                                  0x470); // UNVERIFIED 0x1DC54C4 reads this before changing shape
	}

	// Process lifetime, one reference per immutable capsule. The proxy takes its own reference.
	// UNVERIFIED 0x16583F0 allocates a capsule (VTABLE 1348320), stores radius at +14 and calls
	// UNVERIFIED 0x1658F90 with the endpoints. Match the measured bottom of the player compound.
	inline Shape* Capsule(float bottom, float height)
	{
		static REL::Relocation<Shape* (*)(const RE::hkVector4f&, const RE::hkVector4f&, float)> make{
		    REL::Offset(0x16583F0)}; // UNVERIFIED capsule factory
		return make(RE::hkVector4f{0, 0, bottom + .307f, 0}, RE::hkVector4f{0, 0, bottom + height - .307f, 0}, 0.307f);
	}

	inline Shape* prone{};
	inline Shape* crouch{};
	inline std::atomic<bool> shortened{};
	inline bool EnsureShapes(const Proxy& proxy)
	{
		if (proxy.m_shape && (proxy.m_shape == prone || proxy.m_shape == crouch))
			return prone && crouch;
		// One pair per observed foot offset, bounded even if a compound changes every frame.
		struct Shapes { Shape* low{}; Shape* sneak{}; };
		static std::array<Shapes, 53> cache{};
		const auto key = Stance::FootKey(proxy.m_aabb.min[2]);
		auto& pair = cache[key - 963];
		const float bottom = -key * .001f;
		if (!pair.low) pair.low = Capsule(bottom, .821f);
		if (!pair.sneak) pair.sneak = Capsule(bottom, 1.424f);
		if (!pair.low || !pair.sneak) return false;
		prone = pair.low;
		crouch = pair.sneak;
		return true;
	}

	inline Shape* Original(Controller& c)
	{
		const auto index = static_cast<unsigned>(c.shapeType.underlying());
		return index < 2 ? c.shapes[index].get() : nullptr; // UNVERIFIED 0x82C140 and 0x82C153
	}

	inline void Report(Controller& c, Proxy& proxy)
	{
		const auto* active = proxy.m_shape;
		const auto* stock = Original(c);
		if (!active || !stock) return;
		auto transform = proxy.m_transform;
		transform.m_translation = RE::hkVector4f{0,0,0,0};
		RE::hkAabb full{};
		stock->CalcAabb(transform, full); // UNVERIFIED slot 06, as for the head shape
		REX::INFO("original z {:.4f} {:.4f}", full.min[2], full.max[2]);
		const auto& box = proxy.m_aabb;
		REX::INFO("shape slot {} stock {} type {} active {} radius {:.4f} height {:.4f} bounds {:.4f} {:.4f} {:.4f} {:.4f} {:.4f} {:.4f}",
			static_cast<unsigned>(c.shapeType.underlying()), active == stock, static_cast<int>(stock->GetType()),
			static_cast<int>(active->GetType()), c.radius, c.height,
			box.min[0],box.min[1],box.min[2],box.max[0],box.max[1],box.max[2]); // UNVERIFIED shape slot 04, proxy +80
	}

	inline bool Compatible(Controller& c, Proxy& proxy)
	{
		if (c.shapeType.underlying() != 1 || !Original(c) || !proxy.m_world)
			return false;
		if (proxy.m_shape == prone || proxy.m_shape == crouch)
			return proxy.m_shape != nullptr;
		const auto& box = proxy.m_aabb;
		return proxy.m_shape == Original(c) && proxy.m_shape->GetType() == RE::hknpShapeType::Enum::kDynamicCompound &&
			Stance::StockBounds(c.radius, box.min[2], box.max[2], box.min[0], box.max[0], box.min[1], box.max[1]);
	}

	inline bool Clear(Proxy&, Shape*);

	inline bool Set(Controller& c, Proxy& proxy, Shape* target)
	{
		if (!target)
			return false;
		if (proxy.m_shape == target)
			return true;
		// Final guard for all paths, including retries and cleanup on interrupted updates.
		if (target != prone && !Clear(proxy, target))
			return false;
		RE::hkVector4f pos{};
		c.GetPositionImpl(pos, false);
		c.SetShapeImpl(target, pos); // UNVERIFIED slots 33 and 43, same sequence as 0x1D99080
		if (proxy.m_shape != target)
			return false;
		shortened = target == prone || target == crouch;
		return true;
	}

	// Query the whole destination at the existing foot position. Discard the player's own group.
	class Clearance final : public RE::hknpClosestHitCollector
	{
	  public:
		unsigned group{};
		unsigned self{};
		void AddHit(const RE::hknpCollisionResult& hit) override
		{
			const auto& info = hit.hitBodyInfo;
			if (info.bodyId.m_value == self || (group && info.shapeCollisionFilterInfo.val().GetSystemGroup() == group))
				return;
			if (hit.fraction.val() < -0.001f)
				RE::hknpClosestHitCollector::AddHit(hit);
		}
	};

	inline bool Clear(Proxy& proxy, Shape* target)
	{
		auto world = proxy.m_world;
		if (!world || !target || !world->GetCollisionFilter())
			return false;
		RE::hknpClosestPointsQuery query{};
		query.m_filter = world->GetCollisionFilter();
		query.m_filterData.m_collisionFilterInfo = proxy.m_collisionFilterInfo;
		query.m_shape = target;
		Clearance collector;
		collector.group = proxy.m_collisionFilterInfo >> 16;
		collector.self = proxy.m_bodyId.m_value;
		world->GetClosestPoints(query, proxy.m_transform, &collector); // UNVERIFIED ID 1053489, 0x151FF30
		return !collector.HasHit();
	}

	inline std::atomic<float> amount{}, ground{}, yaw{}, eyeX{}, eyeY{};
	inline std::atomic<bool> tracePose{};
	inline std::atomic<Stance::Offset> chest{}, origin{};
	inline std::atomic<bool> haveChest{};
	inline std::atomic<RE::NiAVObject*> root{};
	inline std::atomic<unsigned> writes{};
	inline std::atomic<unsigned> busy{};
	inline std::atomic<bool> restored{};
	inline std::atomic<bool> failed{};
	inline void (*original)(Collision*, RE::NiUpdateData&);

	inline bool Belongs(RE::NiAVObject* node, RE::NiAVObject* owner)
	{
		for (int depth = 0; node && depth < 48; ++depth, node = node->parent)
			if (node == owner)
				return true;
		return false;
	}

	// NiCollisionObject::UpdateWorldData (ID 844205 slot 29, 0x1D81170).
	// Normal animation reposes the bodies after PlayerUpdate. Apply our pose only AFTER that sync.
	inline void Sync(Collision* object, RE::NiUpdateData& data)
	{
		original(object, data);
		if (!root.load())
			return;
		++busy;
		const auto weight = amount.load();
		const auto owner = root.load();
		auto node = object->GetSceneGraphObject();
		if (owner && Belongs(node, owner))
		{
			const auto body = object->GetBody(); // UNVERIFIED 0x1D7F660
			if (body && (body->m_collisionFilterInfo & 127) == 8)
			{
				if (!weight)
				{
					// A normal player biped sync has now run since the last low pose.
					restored = true;
					--busy;
					return;
				}
				RE::hkTransformf pose{};
				if (object->GetTransform(pose))
				{ // UNVERIFIED 0x1D80260
					// Spread the crouched body lengthwise along the player's heading. Read the unmodified
					// skeleton each time so repeated updates cannot accumulate a displacement.
					const float base = ground.load();
					const float heading = yaw.load();
					static REL::Relocation<float*> units{REL::Offset(0x58CEAB0)}; // UNVERIFIED scale from 0x266C7
					const auto& pos = node->world.translate;
					const float x = eyeX.load(), y = eyeY.load();
					const std::string_view name = node->GetName().c_str();
					const auto offset = Stance::BodyOffset(pos.x * *units - x, pos.y * *units - y, pos.z * *units - base, heading,
					                                       name == "Head");
					auto& t = pose.m_translation;
					t[0] = Stance::Blend(t[0], x + offset.x, weight);
					t[1] = Stance::Blend(t[1], y + offset.y, weight);
					t[2] = Stance::Blend(t[2], base + Stance::BodyHeight(name == "Head", *units), weight);
					if (object->SetTransform(pose))
					{
						if (name == "Chest")
						{
							// Publish the target relative to the moving player. Sight blends exactly once.
							const auto anchor = origin.load();
							chest.store(Stance::ChestTarget(anchor, {x,y}, offset, *units));
							haveChest = true;
						}
						++writes; // UNVERIFIED 0x1D80350 dispatches 0x1D6CED0
						if (tracePose && weight == 1)
						{
							RE::hkTransformf measured{};
							if (object->GetTransform(measured))
							{
								const auto& v = measured.m_translation;
								const auto forward = (v[0] - x) * std::sin(heading) + (v[1] - y) * std::cos(heading);
								if (name == "Head" && body->m_shape) // UNVERIFIED hknpBody +48
								{
									RE::hkAabb bounds{};
									body->m_shape->CalcAabb(measured, bounds); // UNVERIFIED hknpShape slot 06
									REX::INFO("head bounds {:.2f} to {:.2f} above feet, top {:.2f} above center",
									          (bounds.min[2] - base) / *units, (bounds.max[2] - base) / *units,
									          (bounds.max[2] - v[2]) / *units);
								}
								REX::INFO("biped {} {:X} readback forward {:.3f} up {:.3f}", name, body->m_id.m_value, forward,
								          v[2] - base);
							}
						}
					}
					else
						failed = true;
				}
				else
					failed = true;
			}
		}
		--busy;
	}

	inline void Publish(RE::PlayerCharacter& p, float value)
	{
		static REL::Relocation<float*> units{REL::Offset(0x58CEAB0)}; // UNVERIFIED scale from 0x266C7
		ground = p.GetPosition().z * *units;
		if (value)
		{
			RE::NiPoint3 eye{}, dir{};
			p.GetEyeVector(eye, dir, true);
			origin.store({p.GetPosition().x * *units, p.GetPosition().y * *units});
			eyeX = eye.x * *units;
			eyeY = eye.y * *units;
			yaw = dir.x * dir.x + dir.y * dir.y > .0001f ? std::atan2(dir.x, dir.y) : p.GetAngleZ();
			root = p.Get3D(false);
		}
		amount = value;
	}

	inline void Install()
	{
		REL::Relocation<std::uintptr_t> table{REL::ID(844205)};                         // UNVERIFIED biped sync
		original = reinterpret_cast<decltype(original)>(table.write_vfunc(0x29, Sync)); // UNVERIFIED 1D81170
	}
}
