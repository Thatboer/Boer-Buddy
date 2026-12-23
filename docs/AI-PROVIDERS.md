# AI providers in BOER Buddy

BOER Buddy is the desktop companion app created by Jesse Bohmer. App-identity questions are answered consistently without a provider call. Gemini, Claude, ChatGPT and local models still have their own distinct providers and provenance. General chats carry a trusted app-identity instruction; the app never claims its creator developed someone else’s model.

BOER Buddy supports cloud AI through your own provider credentials and supports
local AI separately. The Buddy app itself does not require a paid subscription.
Provider usage, eligibility, data handling, billing and quotas depend on the
selected service. A ChatGPT or Claude consumer subscription is not a guarantee
of API credits.

## Choose a provider

| Provider | Setup | Where inference runs |
| --- | --- | --- |
| ChatGPT | Use the existing BOER ChatGPT sign-in helper with an eligible account. | OpenAI |
| Gemini | Create an API key in Google AI Studio; connect it in BOER PC's AI providers tab. | Google |
| Claude | Create a Claude API key in the Claude Console; connect it in BOER PC's AI providers tab. | Anthropic |
| BoerGPT / LM Studio / Ollama | Run the local AI server and choose its OpenAI-compatible base URL. | Your own computer |

For Gemini and Claude, use the Windows **BOER PC** integration manager, rather
than entering a key on the panel. The helper verifies a key by fetching the
available model catalog; it does not generate a test completion as part of
setup. Select the matching provider and an available model in Buddy's settings.
When the provider key is changed or forgotten, Buddy invalidates its old
connection identity so previous chat history is not sent to the new key.

- Gemini key: [Google AI Studio API keys](https://aistudio.google.com/apikey)
- Claude key: [Claude Console](https://console.anthropic.com/)
- Local: use your server's documented OpenAI-compatible URL ending in `/v1`.
  The PC and panel configuration must point to that PC, not the panel's own
  loopback address. The USB link can relay the optional fixed local API when
  configured by its PC helper. See [USB Link](USB-LINK.md).

## Privacy and limits

- Gemini and Claude keys are encrypted in Windows DPAPI-protected, per-user
  storage. They are not sent in panel firmware, panel settings, URLs, local HTTP
  payloads, or logs. The only network destination for each key is the provider's
  official HTTPS API. Redirects are not followed.
- On cloud AI, chat text and the bounded recent conversation are sent to your
  selected provider only on an explicit chat request. No continuous screen
  capture, image uploads, voice recordings or system data are sent by these
  adapters. Screen analysis is a separate, explicitly reviewed local-model
  feature; the cloud adapters reject image payloads.
- Chat requests permit text only, at most 11 recent messages and 32 KiB of text.
  A single request caps generation at 1,536 output tokens, with at most 6,000
  UTF-8 bytes of text delivered to the panel. Long responses may therefore
  require a shorter prompt or a follow-up. No tools, arbitrary upstream URLs,
  automatic model call retries or automatic provider switching are supported.
- The PC bridge uses a short model-catalog cache. Rejected provider keys, limits,
  unsupported models, insufficient credits, connection failures and incomplete
  responses receive sanitized diagnostic messages rather than exposing a raw
  provider response. A model list does not guarantee inference eligibility or
  remaining quota.
- To remove a saved API key, use **Forget** in the PC integration manager.
  Revoking the key in its provider console is also recommended if it is no
  longer needed. Never paste API keys into issue reports or chat.

## Troubleshooting

| Buddy message | What to check |
| --- | --- |
| API key not configured / API key invalid | Connect the selected provider in BOER PC. Verify the key belongs to your intended provider. |
| API access denied | Check provider project/workspace permissions and eligibility. |
| API billing or credits need attention | Check the selected API provider's billing or credit balance; consumer plan access is separate. |
| API rate or quota limit reached | Check that provider's request and token limits; wait for its reset window if relevant. |
| Model unavailable | Refresh and choose one of the provider's available text models. |
| Reply too long or incomplete | Retry with an explicitly shorter prompt after checking your connection. |
| Connection changed | Refresh available models before continuing. |

If local AI is the better fit, choose a local OpenAI-compatible provider in
Buddy; no Gemini or Claude API key is required. Models, hardware resources and
local server availability remain your responsibility.

The bridge emits an OpenAI-compatible catalog and streaming text responses at
`/gemini/v1/models`, `/gemini/v1/chat/completions`,
`/claude/v1/models` and `/claude/v1/chat/completions` on the authenticated
PC helper. API keys are intentionally not configurable over these routes.

### Official API references

- [Gemini model listing](https://ai.google.dev/api/models) and
  [streaming GenerateContent](https://ai.google.dev/api/generate-content)
- [Claude model catalog](https://platform.claude.com/docs/en/api/models/list),
  [streaming Messages](https://platform.claude.com/docs/en/build-with-claude/streaming)
  and [API errors](https://platform.claude.com/docs/en/api/errors)

The test suite uses local protocol fixtures and mocked provider replies to
validate request shape, model filtering, SSE conversion, bounded responses and
credential isolation. It does not use a real cloud account or exercise live
billing.

Only explicit voice requests receive a brief conversational response instruction across all supported AI providers and local models. The full response stays visible in chat; spoken rendering removes common Markdown, raw URLs, fenced code and excessive length. Typed chat keeps the previous response style.
