# Style: continuous 3D anatomy zoom ("viaje al interior del cuerpo")

Reference the user liked (15 s, 9:16): one single continuous camera move, no cuts. It starts on realistic
skin, the layers peel away (muscle, fat, bone) and the camera dives deeper until it reaches the
microscopic structure (cells, nerve), with white labels and thin leader lines naming each part.

## What makes the look
- Photoreal 3D medical illustration: subsurface-scattered skin, glossy wet tissue, warm palette
  (skin pink, muscle red, fat yellow, bone ivory), dark grey studio background, shallow depth of field.
- **One continuous push-in**: every shot ends where the next one starts; no hard cuts.
- Cutaway anatomy: layers removed like a medical atlas, not gore. No blood splatter, no realistic open wounds.
- Labels: white rounded box, dark text, 1 px white leader line ending in a small circle on the structure.
  Labels appear one at a time, drift with the camera and fade before the next level.
- Light energy effects only where they explain something (white sound waves, glowing nerve signal).

## How to produce it (needs AI video; code and stock cannot reach this look)
1. **Plan levels.** 3–5 "depth levels", one AI clip each (5 s). Example: skin → layers → structure → cells → nerve/brain.
2. **Keyframe each level** with a photoreal image model (`bytedance-seedream-5-pro` or `gemini-3-pro-image`),
   9:16. Prompt pattern:
   `Photorealistic 3D medical illustration, cutaway of <structure>, layers of <A>, <B>, <C> visible,
   glossy wet tissue, subsurface scattering, soft studio light, dark grey background, shallow depth of field,
   anatomical atlas style, no text, no labels, no blood, vertical 9:16`.
   Never ask the model to write labels: models misspell them. Labels are added in post.
   **Vertical format:** `creative_generate_image` has no aspect parameter and writing "9:16" in the prompt is
   ignored (seedream-5-pro defaults to 16:9, 2048x1152). Generate with `estimate_only`, then set
   `aspect_ratio: "9:16"` on the node with `creative_update_node` (check `creative_get_model_schema` first)
   and run that node, so the keyframe is born vertical. Cropping a 16:9 image to 9:16 loses detail.
   Measured: seedream-5-pro, 1 image 2K ≈ 409 credits (the estimate said ~818).
3. **Animate** each keyframe with image→video (`kling-2.5-turbo` value, `kling-3-pro` quality), prompt:
   `slow continuous dolly push-in toward <target>, the outer layer gently peels away revealing <next layer>,
   smooth, no cuts, no camera shake`.
4. **Chain for continuity**: take the LAST frame of clip N (ffmpeg `-sseof -0.05`) and use it as the start
   image of clip N+1, so the zoom never jumps. Join with 6–10 frame cross-dissolves only if a seam shows.
5. **Labels in post** (Pillow overlay over the clip): per label give an anchor point at start and end of
   its window; interpolate linearly so the dot follows the structure; box + line fade in 0.25 s.
   Spanish labels, short (1–3 words). Check every label is anatomically correct (research.md).
6. Narration on top (ElevenLabs), music low, subtle whoosh on each level change.

## Cost (Creator plan or above)
| Item | Model | Credits each | 40 s video |
|---|---|---|---|
| Keyframe image | seedream-5-pro | ~820 | 5 → ~4,100 |
| 5 s clip | kling-2.5-turbo | ~2,120 | 8 → ~17,000 |
| 5 s clip (premium) | kling-3-pro | ~5,090 | 8 → ~40,700 |
| Narration ~40 s | eleven_v4 | ~375 | ~375 |

Value version ≈ 21,500 credits per 40 s video (~6 videos/month on Creator, 131k credits). A 15 s version like the
reference needs 3 clips ≈ 9,300 credits. Cheaper fallback: keyframes only (~4,100) + code camera push-ins
and cross-zoom transitions; it looks like a slideshow-zoom, not true continuous motion. Always show the
estimate and get approval before generating (see `ai-generation.md`).

## Lessons from the first production (projects/por-que-duele-tanto-cortarse-con-papel)
- **Chain with start + end frames.** kling-2.5-turbo takes `start_frame` and `end_frame` ports: wire keyframe L(n)
  to start and L(n+1) to end (`creative_connect_flow_nodes`, `target_port: "end_frame"`). Every clip then ends
  exactly where the next begins, so the zoom is seamless with no last-frame extraction.
- **Set the clip node params** with `creative_update_node`: `{"duration_secs": 5, "aspect_ratio": "9:16",
  "cfg_scale": 0.5, "negative_prompt": "blood, gore, text, labels, extra fingers, extra limbs, ..."}`.
- **Moderation:** words like "tears", "ripping", "torn" next to "skin" got a clip blocked
  (`internal_moderation`; not charged). Use "presses into", "the thin outer layers separate",
  "educational scientific 3D animation".
- **Real cost measured:** keyframe seedream-5-pro 2K = 409 credits; kling-2.5-turbo 5 s = 1,060 (one clip billed
  2,121); voice 33 s = 309. A 35 s, 7-level video cost ≈ 13,000 credits (estimates showed ~18,000).
- **Compositor:** copy `render_zoom.py` + `label_positions.json` from that project. Labels are
  `[t_in, t_out, text, box_xy, anchor_start, anchor_end]` in global seconds; find coordinates by extracting frames
  with a 108 px grid. Captions use the word timings returned by the speech poll.
- Known AI defects to check: angle jumps mid-clip, extra limbs in the background (crop in post).
