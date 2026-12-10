# AI image and video generation (ElevenLabs Creative)

Use this when a shot needs realism that code-drawn graphics or free stock cannot give: a specific action,
a person in a specific situation, a macro detail, or a realistic product/object. The ElevenLabs connector
(`mcp__Elevenlabs__creative_*` tools) generates images and videos with several third-party models.
Every generation spends the user's ElevenLabs credits.

## Decide the source for each shot first
Pick the cheapest source that is good enough, in this order:
1. **Code-generated** (Pillow/FFmpeg motion graphics): diagrams, labels, steps, numbers, abstract processes.
2. **Free stock** (e.g. Mixkit; log the licence): generic real-world shots such as people cycling, water, a kitchen.
3. **AI image + camera move** (Ken Burns or a slow push-in in code): realistic still moments, objects, macro shots, anatomy illustrations.
4. **AI image → AI video** (animate the approved image): shots that need real motion and do not exist in stock.
5. **AI text → video**: only when there is no good keyframe; it is harder to control and costs the most.

Mark each shot's source in `scenes.json` with `asset_status` (`code_generated`, `stock`, `generated_ai`,
`needs_asset`) and keep the prompt there.

## Credit costs (measured 2026-12-10 with `estimate_only`; re-check, prices change)
| Use | model_id | Credits per take | ≈ USD |
|---|---|---|---|
| Image, cheap draft / volume | `bytedance-seedream-5-lite` | ~210 | 0.04 |
| Image, fast | `gemini-3.1-flash-image` | ~410 | 0.08 |
| Image, photorealism (recommended) | `bytedance-seedream-5-pro` | ~820 | 0.16 |
| Image, character consistency across shots / edits | `gemini-3-pro-image` | ~1,220 | 0.24 |
| Video 5 s, quick draft | `ltx-v2-fast` | ~1,450 | 0.29 |
| Video 5 s, good value (recommended) | `kling-2.5-turbo` | ~2,120 | 0.42 |
| Video 5 s, high quality | `kling-3-pro` | ~5,090 | 1.02 |
| Video 5 s, cinematic, native audio | `veo-3.1-fast-generate-001` | ~7,270 | 1.45 |
| Video 5 s, connector default | `bytedance-seedance-v2.5` | ~14,000 | 2.80 |

Typical 40 s video with 4 AI shots (4 images with seedream-5-pro + 4 clips with kling-2.5-turbo):
about 11,800 credits (≈ USD 2.40). The voice (eleven_v4, ~40 s) cost ~750 credits.

## Mandatory workflow
1. **Plan.** List the AI shots in the storyboard with their prompt, model and duration. Keep AI clips
   short (5 s) and use them only where they explain or hook; the rest stays code or stock.
2. **Price.** Call the generation tool with `estimate_only: true` for each shot. Show the user one table:
   shot, model, credits, total. **Do not generate until the user approves the total.** A standing budget
   the user gave in writing counts as approval up to that amount.
3. **One flow per project.** Call `creative_create_flow` once and pass its `flow_id` to every call, so an
   image can feed a video (`connect_from`). Note the flow URL in the asset manifest.
4. **Keyframe first.** Generate the still with `generations_count: 1` (the image tool defaults to 4,
   which costs 4×; use more only if the user wants options). Review it visually before animating.
5. **Animate the approved still.** `creative_generate_video` with `connect_from: [<image node_id>]` and a
   prompt that describes only the motion and the camera.
6. **Poll, never retry.** Poll `creative_get_flow_run_status` every `poll_after_seconds` until
   `all_completed` or `has_failures`. Never call a generation tool again to "retry": it charges again.
   If a run fails, report it and ask before running it again.
7. **Store and normalise.** Use `scripts/ai_assets.py add ...` with the result URL. It downloads to
   `projects/<slug>/assets/ai/`, makes a 1080x1920 30 fps version and records model, prompt, credits,
   flow URL and date in `assets/ai/manifest.json`.
8. **Composite.** Use the normalised file as a scene background (same way as stock footage), then add
   titles, labels and subtitles in code. Never rely on text rendered by the model.
9. **QC.** Check every AI frame for deformed hands, extra limbs, warped bikes/objects, flicker, fake
   logos or watermarks and wrong anatomy. Replace or crop anything that fails.

## Prompt rules for realism
- English prompts usually follow better; keep narration and on-screen text in Spanish.
- Recipe: subject + specific action + setting + composition (vertical 9:16, subject in the centre safe
  zone) + camera/lens (e.g. "85mm, shallow depth of field") + light (e.g. "golden hour backlight") +
  texture/material + mood + "photorealistic, natural skin texture, documentary style".
- For video: one camera move (slow dolly in, side tracking, static), 5 s, one action. Complex choreography breaks.
- Negative intent (write it as plain constraints): no text, no logos, no watermarks, no extra fingers,
  no distorted bicycles or objects, no flicker.
- Read `creative_get_model_guide` the first time you prompt a model.
- Keep the channel look: when shots must match, reuse the same description of person, clothes, light
  and palette, or use `gemini-3-pro-image` with the previous image as reference.

## Honesty, health and rights
- AI shots are illustrative reconstructions. Never present them as real evidence, real patients or real
  results; add "Imagen ilustrativa" on screen when it could be taken as documentary.
- Anatomy: the models often invent anatomy. Check bones, muscles and nerves against the sources in
  `research.md`; for precise anatomy prefer code diagrams or reviewed reference images.
- Do not generate real, identifiable people, celebrities, brands or logos.
- Check the user's ElevenLabs plan allows commercial use of the generated media; note it in the QC report.
