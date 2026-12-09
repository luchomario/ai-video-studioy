# ElevenLabs integration notes

Use the official ElevenLabs API documentation for the current endpoint, request schema, model availability, voice settings, and rate limits. Do not assume endpoints or model IDs remain constant.

## Configuration
- Environment variable: `ELEVENLABS_API_KEY`
- Environment variable: `ELEVENLABS_VOICE_ID`
- Optional: `ELEVENLABS_MODEL_ID` (choose a currently supported multilingual model from the account/docs)
- Never store credentials in source control, `.env` committed to git, logs, prompts, or generated reports.

## Operational rules
1. Confirm the script is approved before synthesis.
2. Confirm the configured voice is licensed/authorized for the intended use.
3. Make one short test sample before generating a long narration when voice settings change.
4. Save the exact narration text next to the audio file.
5. Check pronunciation of names, acronyms, numbers, dates, units, and Chilean/Latin American terms.
6. Do not clone or imitate a real person's voice without documented authorization.
7. Treat paid character/API usage as requiring user approval unless the user has explicitly authorized a budget.

The Skill should ask Claude to consult current official API docs before implementing or changing API calls. Avoid embedding a fixed endpoint or model identifier in reusable instructions.
