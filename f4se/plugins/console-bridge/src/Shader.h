#pragma once

#include <string_view>

namespace Draw
{
	// The shaders of Draw.cpp, apart so that the tests can compile them.
	//
	// Colors are worked out in linear light and written as they are shown. The alpha of the picture says where the model is.
	inline constexpr std::string_view SHADER{ R"(
		cbuffer Scene : register(b0) { float4 toScreen[3]; float4 toRight; float4 toTop; float4 toViewer; };
		cbuffer Mesh : register(b1)
		{
			float4 world[3];
			float4 uv;             // offset, scale
			float4 tint;           // rgb, alpha
			float4 specular;       // rgb, smoothness
			float4 options;        // alpha test, palette row, nearer, effect
			float4 has;            // color, normal map, smoothness map, palette
			float4 stored;         // color and palette textures hold stored values, not linear; use the vertex color, its alpha
		};
		cbuffer Bones : register(b2) { float4 bones[768]; };
		Texture2D colorMap : register(t0);
		Texture2D normalMap : register(t1);
		Texture2D smoothMap : register(t2);
		Texture2D paletteMap : register(t3);
		SamplerState wrapped : register(s0);
		SamplerState clamped : register(s1);

		struct Input
		{
			float4 position : POSITION;
			#ifdef HAS_UV
			float2 uv : TEXCOORD0;
			#endif
			#ifdef HAS_NORMAL
			float4 normal : NORMAL;
			#endif
			#ifdef HAS_TANGENT
			float4 tangent : TANGENT;
			#endif
			#ifdef HAS_COLOR
			float4 color : COLOR;
			#endif
			#ifdef HAS_SKIN
			float4 weights : BLENDWEIGHT;
			uint4 indices : BLENDINDICES;
			#endif
		};
		struct Middle
		{
			float4 position : SV_Position;
			float2 uv : TEXCOORD0;
			float3 normal : TEXCOORD1;
			float3 tangent : TEXCOORD2;
			float3 bitangent : TEXCOORD3;
			float4 color : TEXCOORD4;
		};

		float3 Linear(float3 a_stored) { return pow(abs(a_stored), 2.2); }

		Middle VS(Input a_in)
		{
			Middle o;
			float4 rows[3] = { world[0], world[1], world[2] };
			#ifdef HAS_SKIN
			float total = max(dot(a_in.weights, 1), 0.0001);
			[unroll] for (int r = 0; r < 3; ++r) {
				rows[r] = (bones[a_in.indices.x * 3 + r] * a_in.weights.x + bones[a_in.indices.y * 3 + r] * a_in.weights.y +
					bones[a_in.indices.z * 3 + r] * a_in.weights.z + bones[a_in.indices.w * 3 + r] * a_in.weights.w) / total;
			}
			#endif
			float4 local = float4(a_in.position.xyz, 1);
			float4 place = float4(dot(rows[0], local), dot(rows[1], local), dot(rows[2], local), 1);
			o.position = float4(dot(toScreen[0], place), dot(toScreen[1], place), dot(toScreen[2], place) - options.z, 1);
			o.uv = 0;
			o.normal = 0;
			o.tangent = 0;
			o.bitangent = 0;
			o.color = 1;
			#ifdef HAS_UV
			o.uv = a_in.uv * uv.zw + uv.xy;
			#endif
			#ifdef HAS_NORMAL
			float3 normal = a_in.normal.xyz * 2 - 1;
			o.normal = float3(dot(rows[0].xyz, normal), dot(rows[1].xyz, normal), dot(rows[2].xyz, normal));
			#ifdef HAS_TANGENT
			float3 tangent = a_in.tangent.xyz * 2 - 1;
			float3 bitangent = float3(a_in.position.w, a_in.normal.w * 2 - 1, a_in.tangent.w * 2 - 1);
			o.tangent = float3(dot(rows[0].xyz, tangent), dot(rows[1].xyz, tangent), dot(rows[2].xyz, tangent));
			o.bitangent = float3(dot(rows[0].xyz, bitangent), dot(rows[1].xyz, bitangent), dot(rows[2].xyz, bitangent));
			#endif
			#endif
			#ifdef HAS_COLOR
			o.color = a_in.color;
			#endif
			return o;
		}

		float3 Unit(float3 a_vector) { return a_vector / max(length(a_vector), 0.0001); }

		float4 PS(Middle a_in) : SV_Target
		{
			float4 color = has.x > 0 ? colorMap.Sample(wrapped, a_in.uv) : float4(0.5, 0.5, 0.5, 1);
			float3 vertexColor = stored.z > 0 ? a_in.color.rgb : 1;
			if (has.w > 0) {
				float column = stored.x > 0 ? color.g : pow(abs(color.g), 1 / 2.2);
				float3 found = paletteMap.SampleLevel(clamped, float2(column, options.y * vertexColor.r), 0).rgb;
				color.rgb = stored.y > 0 ? Linear(found) : found;
				vertexColor = 1;
			} else if (stored.x > 0 && has.x > 0) {
				color.rgb = Linear(color.rgb);
			}
			float alpha = color.a * tint.a * (stored.w > 0 ? a_in.color.a : 1);
			clip(alpha - options.x);
			color.rgb *= tint.rgb * vertexColor;

			float3 lit = color.rgb;
			if (options.w == 0) {
				float3 normal = dot(a_in.normal, a_in.normal) > 0 ? Unit(a_in.normal) : toViewer.xyz;
				if (has.y > 0 && dot(a_in.tangent, a_in.tangent) > 0) {
					float2 bump = normalMap.Sample(wrapped, a_in.uv).rg * 2 - 1;
					float up = sqrt(saturate(1 - dot(bump, bump)));
					normal = Unit(Unit(a_in.tangent) * bump.x + Unit(a_in.bitangent) * bump.y + normal * up);
				}
				// Seen from behind, a surface is lit as if it faced the viewer.
				if (dot(normal, toViewer.xyz) < 0) {
					normal = Unit(normal - 2 * dot(normal, toViewer.xyz) * toViewer.xyz);
				}
				float2 mask = has.z > 0 ? smoothMap.Sample(wrapped, a_in.uv).rg : float2(0.3, 0.5);
				float smoothness = saturate(specular.w * mask.g);
				float shine = exp2(2 + 9 * smoothness);
				float3 shown = specular.rgb * mask.r;

				float3 directions[3] = {
					Unit(-0.5 * toRight.xyz + 0.8 * toTop.xyz + 0.7 * toViewer.xyz),
					Unit(0.9 * toRight.xyz + 0.1 * toTop.xyz + 0.5 * toViewer.xyz),
					Unit(0.1 * toRight.xyz - 0.8 * toTop.xyz + 0.4 * toViewer.xyz)
				};
				float strengths[3] = { 1.5, 0.6, 0.25 };
				float3 light = 0.35;
				float3 gloss = 0;
				[unroll] for (int i = 0; i < 3; ++i) {
					float facing = saturate(dot(normal, directions[i]));
					float3 middle = Unit(directions[i] + toViewer.xyz);
					light += strengths[i] * facing;
					gloss += strengths[i] * facing * pow(saturate(dot(normal, middle)), shine) * (shine + 8) / 25;
				}
				// What a studio would mirror: bright above, dark below.
				float3 mirrored = reflect(-toViewer.xyz, normal);
				float sky = smoothstep(-0.4, 0.9, dot(mirrored, toTop.xyz));
				lit = color.rgb * light + shown * (gloss + sky * 0.5 * smoothness);
			}
			lit = lit / (1 + 0.15 * lit);
			return float4(pow(saturate(lit), 1 / 2.2), saturate(alpha));
		}
	)" };
}
