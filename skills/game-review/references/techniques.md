# Game review technique index

Use the [checklist procedure](production-quality.md#account-for-a-checklist).
Each question suggests what to inspect in a replay, setting or trace. Choose
one comparison at a time. Treat the listed techniques as alternatives or
related checks. Keep the game's intended look and controls as the baseline.

For a full review, use these three questions to divide the work or check
coverage yourself. The 17 areas contain **344 distinct entries**. Count each
comma-separated entry once. Keep slash-separated alternatives together.
Two areas in the first group list cloud shadows. Count them once.

| Review question | Areas | Distinct entries |
| --- | --- | --- |
| Can the player read the scene as light changes? | Lighting, Shadows and occlusion, Reflections, Ray and path tracing, Atmosphere and sky | 112 |
| Can the player recognize surfaces and navigate? | Materials and surfaces, Geometry and detail, Water, Foliage and nature, World building | 116 |
| Can the player act and perceive the result in time? | Post-processing and camera, Anti-aliasing and upscaling, Animation and characters, VFX and physics, Game feel, Audio, Performance | 116 |

## Lighting

- **Does light follow moving objects and changing rooms?** Global illumination (GI), real-time GI, baked GI, lightmaps, light probes, irradiance volumes.
- **Where does indirect light disappear or lag?** DDGI, radiance cache, surfel GI, voxel GI (VXGI), screen-space GI (SSGI), Lumen-style hybrid GI.
- **Do corners stay readable without glowing through walls?** Multi-bounce indirect light, color bleeding, light leaking prevention, light portals.
- **Does the sky fill match sheltered and exposed surfaces?** Sky light, skylight occlusion, bent normals, spherical harmonics (SH) lighting, image-based lighting (IBL), HDRI environment lighting.
- **Does a light match the source the player sees?** Directional light, point / spot / rect / area lights, LTC area lights, IES light profiles, light functions / gobos / cookies, emissive lighting, practical lights.
- **Does the character stand out from the scene?** Motivated lighting, three-point lighting, rim light, bounce card / fill light.
- **What changes when many lights overlap?** Clustered forward / deferred lighting, tiled lighting, many-light sampling, ReSTIR, MegaLights-style stochastic lighting.
- **Does the route stay readable across a day cycle?** Physical sun and sky, physically based light units (lux / lumens / candela), Kelvin color temperature, time-of-day lighting.

## Shadows and occlusion

- **Does a shadow jump at a distance boundary?** Shadow maps, cascaded shadow maps (CSM), cascade blending, virtual shadow maps.
- **Do edges crawl or separate from the caster?** PCF soft shadows, PCSS, shadow bias / slope bias.
- **Does a moving object stay grounded at the screen edge?** Contact shadows, screen-space shadows, distance field shadows, capsule shadows, ray-traced shadows, cloud shadows.
- **Do small recesses darken twice or flicker in motion?** Ambient occlusion (AO), SSAO, HBAO+, GTAO, horizon-based occlusion, ray-traced AO (RTAO), distance field AO, baked AO.
- **Do sheltered surfaces still sparkle?** Specular occlusion, micro-shadowing.

## Reflections

- **What happens when the reflected object leaves the screen?** Screen-space reflections (SSR), Hi-Z SSR, stochastic SSR, hybrid reflections (SSR + RT fallback).
- **Does a landmark slide as the observer moves?** Reflection probes, reflection captures, box-projected / parallax-corrected cubemaps, planar reflections, ray-traced reflections.
- **Do grazing highlights flicker on rough surfaces?** Glossy reflections, Fresnel, specular highlights, specular anti-aliasing.

## Ray and path tracing

- **Does the trace show a spike when geometry moves?** Hardware ray tracing, ray queries / inline ray tracing, bounding volume hierarchy (BVH), TLAS / BLAS.
- **Which lighting change affects the cue in the fallback view?** RT global illumination (RTGI), RT reflections, RT shadows, RT translucency, RT caustics, path tracing.
- **Do bright specks or trails persist after a cut?** Denoising, SVGF / temporal denoiser, NRD-style denoising, importance sampling, blue noise sampling.

## Materials and surfaces

- **Can players tell materials apart under neutral light?** PBR, metallic / roughness workflow, albedo / base color, roughness maps, GGX / microfacet BRDF, multi-scatter energy compensation.
- **Does apparent depth agree with the silhouette?** Normal maps, detail normal maps, height maps, parallax occlusion mapping (POM), displacement, tessellation, micro-displacement.
- **Where do seams show at transitions?** Triplanar mapping, layered materials, material blending, vertex color blending, height-based blending.
- **Does the finish change convincingly with angle?** Clear coat, anisotropy, sheen, thin-film iridescence.
- **Does backlighting erase surface detail?** Subsurface scattering (SSS), screen-space subsurface scattering, translucency, two-sided foliage shading, transmission.
- **Can players spot distracting repetition at play distance?** Detail textures, texture atlases, trim sheets, tileable textures, texture bombing / anti-tiling, stochastic texturing, procedural materials.
- **Does wear follow use and survive a change of view?** Decals, deferred decals, mesh decals, wear and tear / edge wear, weathering, grime / dirt masks, curvature maps.
- **Does surface state communicate traversal conditions?** Wetness / rain puddles, snow accumulation, moss / age layers.

## Geometry and detail

- **Does a distant shape change identity on approach?** Level of detail (LOD), HLOD, virtual geometry (Nanite-style), impostors, octahedral impostors, billboards, mesh simplification.
- **Do repeated objects cause a submission spike?** Meshlets / cluster culling, GPU-driven rendering, indirect draw, instancing, hierarchical instanced meshes.
- **Do edge highlights and outlines survive rotation?** Bevel / chamfer edges, weighted normals, smoothing groups, silhouette detail, kitbashing, modular assets.
- **Does an object appear too late after a turn?** Frustum culling, occlusion culling, Hi-Z occlusion, distance culling.
- **How long do surfaces stay blurry after arrival?** Streaming, virtual texturing, runtime virtual texturing, mipmapping, texture streaming.

## Atmosphere and sky

- **Does distance haze preserve the route?** Physical sky atmosphere, Rayleigh scattering, Mie scattering, aerial perspective, height fog, exponential height fog, volumetric fog, froxel fog.
- **Can players track cues passing through bright shafts?** God rays / light shafts, crepuscular rays, volumetric clouds, cloud shadows.
- **Does the horizon stay legible at night?** Sky dome, star field / night sky, moonlight.
- **Which weather layer masks the cue?** Weather system, rain / snow particles, wind system, dust / haze, heat shimmer.

## Water

- **Does a floating object follow the visible surface?** FFT ocean, Gerstner waves, shoreline waves, flow maps, ripples.
- **Can players identify depth and the crossing point?** Water caustics, underwater fog, refraction, foam, depth-based water color, water reflections, wet surfaces.

## Foliage and nature

- **Do roots stay anchored as the player passes?** Foliage wind animation, vertex wind, Pivot Painter, grass instancing, grass interaction.
- **Do leaves shimmer or change brightness at distance?** Tree impostors, foliage translucency, leaf backlighting, alpha-to-coverage, dithered LOD transition.
- **Do plants obscure paths or float above slopes?** Procedural scattering, biome rules, ground cover, rocks and debris scattering, terrain blending, landscape layers.

## Post-processing and camera

- **Can players see into shade immediately after a cut?** HDR rendering, tone mapping, ACES, filmic tone curve, AgX, auto-exposure / eye adaptation, EV100 exposure, local exposure.
- **Do warning colors retain their meaning between scenes?** Color grading, LUTs, white balance.
- **Does looking toward a light hide the target?** Bloom, lens flare, anamorphic flare, depth of field (DoF), bokeh.
- **Which layer smears edges or strains the eye in motion?** Motion blur, per-object motion blur, chromatic aberration, vignette, film grain, lens distortion, sharpening.
- **Does the view give enough time to react?** Physical camera (aperture / shutter / ISO), cine camera, focal length / sensor size, camera shake.

## Anti-aliasing and upscaling

- **Does a thin edge disappear even at native resolution?** MSAA, FXAA, SMAA.
- **Does the edge leave a trail during a pan?** TAA, temporal reprojection, jitter, motion vectors.
- **Does detail change with the internal resolution or reconstruction mode?** TSR, DLSS, FSR, XeSS, dynamic resolution.
- **Do displayed frames and input response tell different stories?** Frame generation.

## Animation and characters

- **Do joints and feet follow the terrain across rigs?** Skeletal animation, control rig, inverse kinematics (IK), full-body IK, foot IK / foot placement, retargeting.
- **Does a turn or transition shift a contact frame?** Motion matching, animation blending, blend spaces, state machines, root motion, motion warping.
- **Do reactions preserve player control and pose clarity?** Procedural animation, additive animation, ragdoll, physical animation, secondary motion.
- **Do moving details clip through the body?** Cloth simulation, hair / groom, strand hair.
- **Does the intended expression read at gameplay distance?** Facial animation, blend shapes / morph targets, eye shading, skin shading.

## VFX and physics

- **Does a burst hide the next action or intersect the floor?** Particle systems, GPU particles, Niagara-style VFX, flipbook textures, soft particles, impact effects, screen-space effects.
- **Does the effect follow the event as objects move?** Fluid simulation, smoke / fire simulation, destruction, fracture, debris.
- **Do collisions match the apparent shape and speed?** Rigid body physics, vehicle physics, soft body.

## Game feel

- **What happens one input early or late?** Coyote time, input buffering, animation canceling, responsive controls.
- **Can players track a target and regain control after impact?** Hit stop, screen shake, camera lag / smoothing, camera look-ahead, juice, haptics / rumble.
- **Can players anticipate the action and see it finish?** Easing curves, squash and stretch, anticipation, follow-through.

## Audio

- **Can players locate an event while turning or crossing a doorway?** Spatial audio, HRTF, occlusion / obstruction, reverb zones, convolution reverb, ambisonics, Doppler effect.
- **Can players hear the state change in a busy mix?** Procedural audio, adaptive music, dynamic mixing, footstep surface detection, ambient soundscapes.

## World building

- **Does a repeated route stay navigable across loading boundaries?** World partition / streaming, open world streaming, procedural content generation (PCG), data layers, level instances.
- **Do paths lead to the intended destination at play speed?** Landscape sculpting, spline tools, road generation, composition, leading lines, scale reference.
- **Which detail draws the first glance at a junction?** Set dressing, environmental storytelling, value hierarchy, color scripting, silhouette readability, clutter / props.

## Performance

- **Which work exceeds the target on the actual device?** Frame budget, GPU profiling.
- **Does the hitch recur after first use or on re-entry?** Shader caching, PSO precaching, memory streaming.
- **Does time rise with object count or with covered pixels?** Draw call batching, bindless rendering, overdraw reduction, variable rate shading.
- **Does a trace show idle gaps between dependent passes?** Async compute, render graph.
