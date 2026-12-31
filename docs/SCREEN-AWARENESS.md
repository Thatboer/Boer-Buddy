# Live PC awareness and reviewed screen questions

## Ask Buddy about your PC

In the Windows app or on a paired CrowPanel, ask naturally:
- “What am I listening to right now?”
- “What game am I playing?”
- “What applications do I have open?”
- “What am I doing right now?”
- “How much RAM am I using?”

Buddy answers these directly from a fresh, read-only PC snapshot; no AI
account is required. The media query uses Windows' media sessions, and
application queries inspect visible top-level application windows (including
minimized windows) and the current foreground app. Common games are identified
from their executable name; Java Minecraft uses a local title marker. If
Buddy has focus, open detected games are listed without claiming one is
actively played. Unknown games and players without Windows media metadata
are reported as unknown rather than guessed. This isn't a list of all
background services and it doesn't read browser content, private documents,
passwords, command lines, or arbitrary window titles. PC awareness answers
are not sent to the AI provider, including in later chat history. No activity
log, background app capture or screenshots are added. The existing chosen
voice helper may speak the answer when explicitly requested.

## Reviewed screen awareness (opt-in, local vision)


Buddy can answer a question about a **single screenshot that you review**, captured on
your Windows PC. This is not remote desktop access, live screen sharing, continuous
monitoring, or automatic recording. The feature is off by default and works only
with a locally running vision-capable AI model.

## Setup

1. Open **BOER Integrations** on the Windows computer connected to Buddy.
2. Start a local vision-capable AI model in an application such as LM Studio or
   another local OpenAI-compatible server. Make sure that model supports image
   input and that it is running locally, not configured to relay to a cloud model.
3. In **Screen awareness**, enter the model server's loopback base URL (normally
   `http://127.0.0.1:1234/v1` for LM Studio, or the model's actual local port) and
   its exact vision model ID. Enable screen awareness and save the configuration.
   Turning it on does not capture anything.
4. On Buddy, select the screen awareness capture control. The PC takes one image
   of its primary screen. A small review image is shown on Buddy. Check the
   image for sensitive content before confirming and asking a question.
5. Enter a question and submit only if you want that screenshot sent to the
   configured model. Use a fresh capture for another question. Cancel or discard
   if you do not want to submit. A preview expires after one minute.
6. Disable screen awareness from BOER Integrations whenever you don't want the
   feature available. Keep screenshots of credentials, private conversations,
   personal information, and other people's content out of model requests.

A compatible local vision model must already be installed and loaded; Buddy does
not install a model, initiate cloud use, or require an AI subscription for this
feature. Local models' hardware requirements vary. All inference remains on the
configured host's local endpoint; **do not point that local endpoint at a remote
relay**. Screen awareness intentionally does not accept ChatGPT, Gemini or Claude
cloud endpoints. A model server that requires API credentials is not supported by
this specific endpoint configuration.

## Data flow and limits

- The Windows helper captures the primary screen only when asked. A bounded,
  resized JPEG (at most 1280×720 and 400,000 bytes) and the review bitmap
  (220×124 RGB565, little-endian, exactly 54,560 bytes) are kept in PC RAM.
- The paired device receives only the review bitmap and a random short-lived
  handle. It does not receive or store the full-resolution capture. The preview
  preserves the screen's aspect ratio with letterboxing.
- The screenshot is discarded on cancellation, expiration (60 seconds),
  replacement, or submission. A submitted image is consumed immediately and
  cannot be resubmitted, even if the local model fails. While an already-started
  request is processing, its data still exists in the request's memory. This is
  ordinary ephemeral memory management, not a guarantee of forensic zeroization.
- The PC helper sends the resized image and explicit question in an
  OpenAI-compatible multimodal request to the configured loopback HTTP
  `/v1/chat/completions` route. HTTP redirects and proxy settings are disabled.
  The AI's answer is bounded to 2,500 characters. No provider response body is
  echoed as an error; no screenshot files, continuous captures, or cloud
  screenshot transfers are created by the companion.
- Local/paired device authentication remains required. Use the direct USB
  connection where available; if using LAN, only pair on a trusted private
  network and never expose the companion listener to the internet. The paired
  LAN link is not TLS-encrypted.

## Protocol

| Method and route | Body | Successful result |
|---|---|---|
| GET `/screen/status` | — | `{enabled,ready,width,height}` |
| POST `/screen/capture` | `{}` | `{handle,expires_in:60,width:220,height:124}` |
| GET `/screen/preview/<handle>` | — | Exactly 54,560 bytes (`application/octet-stream`) |
| POST `/screen/ask` | `{handle,question,reviewed:true}` | `{answer}` |
| POST `/screen/discard` | `{handle}` | `{discarded:true}` |

`ready` means the host configuration is enabled and valid; it does not certify the local model is loaded or reachable. Handles are 32 lowercase hexadecimal characters and valid for one preview/session.
The preview must be retrieved before a reviewed question is accepted. The UI must
show it and ask for confirmation; a background job may not trigger capture or
submit a question automatically. These routes cannot change local model settings.
Host-side configuration is stored under Windows user protection, separate from
captures. A disabled or malformed configuration rejects capture by design.

## Troubleshooting

- **Screen awareness is off:** enable it in the PC setup after choosing a local
  vision model.
- **Preview expired:** capture again and review within 60 seconds.
- **Local vision server offline or did not respond:** start the local server,
  confirm the configured address and load a model that supports images. The
  one-time preview was consumed; after fixing the server, start a new capture.
- **Local model denied the request:** use a compatible local model endpoint that
  accepts local requests, not a cloud provider.

The implementation is tested with synthetic images and loopback fake model
responses. A real Windows desktop capture, actual local model recognition, and a
physical CrowPanel review flow must still be tested on the user's equipment.
