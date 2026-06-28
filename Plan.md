# Instant AI — IRCTC Concierge: Architecture & Component Plan

## System Overview

A user speaks into the mobile app → audio streams to the backend → a persistent **Gemini Live** session transcribes in real-time → LangGraph routes through specialized agents → IRCTC is queried/booked → the text response is injected back into the Gemini Live session → synthesized audio streams back to the user.

The key architectural insight: Gemini Live maintains a **single stateful bidirectional WebSocket session** per user that handles both STT and TTS, eliminating the need for two separate audio services and reducing round-trip latency significantly.

```mermaid
flowchart TD
    User["User (Voice)"] -->|Audio stream| MobileApp["React Native App"]
    MobileApp -->|WebSocket audio chunks| APIGateway["API Gateway\n(FastAPI + WebSocket)"]
    APIGateway -->|Audio in| GeminiLive["Gemini Live Session\n(Vertex AI / Google AI SDK)\nBidirectional Audio"]
    GeminiLive -->|Real-time transcription| OrchestratorGraph["LangGraph Orchestrator\n(State Machine)"]
    OrchestratorGraph -->|Intent routing| AgentPool["Agent Pool\n(OpenAI Agents SDK)"]
    AgentPool -->|IRCTC actions| IRCTCService["IRCTC Integration Service"]
    AgentPool -->|Publish events| Kafka["Kafka\n(Event Bus)"]
    Kafka -->|Async tasks| WorkerServices["Worker Services\n(Booking / Payment / Notify)"]
    OrchestratorGraph -->|State persistence| Redis["Redis\n(Session + Cache)"]
    AgentPool -->|Traces| LangSmith["LangSmith"]
    AgentPool -->|Agent metrics| AgentOps["AgentOps"]
    WorkerServices -->|Callbacks| Webhooks["Webhook Receiver"]
    OrchestratorGraph -->|Inject response text| GeminiLive
    GeminiLive -->|Synthesized audio out| APIGateway
    APIGateway -->|Audio stream| MobileApp
    WorkerServices -->|Persist| CloudSQL["Cloud SQL\n(Postgres)"]
```

---

## Component Breakdown

### 1. React Native Mobile App
**Why:** Voice-first conversational UX on iOS and Android from a single codebase.

- **Voice capture:** `expo-av` or `react-native-audio-recorder-player` to record mic audio in raw PCM chunks (16kHz, 16-bit, mono — Gemini Live's required input format)
- **WebSocket client:** Bidirectional real-time streaming with the backend (send PCM audio chunks, receive synthesized audio + transcript text)
- **Streaming audio playback:** Stream PCM audio chunks returned from the Gemini Live session and play as they arrive (via `expo-av` or `react-native-sound`)
- **Chat UI overlay:** Show transcript + booking confirmation cards inline
- **Auth:** JWT-based session, stored in SecureStore
- Key files: `app/`, `services/websocket.ts`, `services/audio.ts`, `components/ChatBubble.tsx`

---

### 2. API Gateway (FastAPI + WebSocket)
**Why:** Python is the natural home for the AI stack (LangGraph, LangChain, OpenAI SDK). FastAPI's async WebSocket support handles streaming audio natively.

- Accepts WebSocket connections per user session
- On session start, opens a **Gemini Live session** (server-side) via `google-generativeai` SDK or Vertex AI
- Proxies incoming audio chunks from the mobile app → Gemini Live session in real-time
- Receives transcription tokens from Gemini Live → forwards to **LangGraph Orchestrator**
- Injects LangGraph's text response back into the Gemini Live session for TTS synthesis
- Streams synthesized audio chunks from Gemini Live → back to the mobile app
- Manages session lifecycle (start/end/resume), including Gemini Live session teardown
- Rate limiting, auth middleware (JWT verification)
- Key files: `src/api/gateway.py`, `src/api/websocket_handler.py`, `src/api/gemini_session.py`

---

### 3. Gemini Live (Audio Layer — STT + TTS)
**Why:** Replaces both Whisper STT and a separate TTS service with a single, low-latency bidirectional audio session. Gemini Live (Gemini 2.0 Flash Live via Vertex AI) is natively hosted on GCP, eliminating cross-cloud latency. It supports Indian English accents well and produces natural-sounding voice output.

**How Gemini Live is used here (audio bridge mode, not full LLM mode):**
- The backend opens one `AsyncSession` per user via `google.generativeai.live` or `vertexai.preview.generative_models`
- Mobile audio → session → real-time transcription tokens streamed back
- Text response from LangGraph → injected into session via `session.send(text=...)` → audio response chunks streamed out
- Gemini Live maintains audio context (speaker diarization, turn-taking) within the session

**Session config:**
```python
# Example session configuration
config = LiveConnectConfig(
    response_modalities=["AUDIO", "TEXT"],  # TEXT for transcription, AUDIO for TTS
    speech_config=SpeechConfig(voice_config=VoiceConfig(language_code="hi-IN")),  # Indian English / Hindi
)
```

- Key files: `src/audio/gemini_live_session.py`, `src/audio/audio_proxy.py`

---

### 4. LangGraph Orchestrator (Core State Machine)
**Why:** LangGraph models the multi-turn booking conversation as a stateful graph — each node is an agent step, edges encode conditional routing. This is the brain of the system.

Nodes (graph states):
- `intent_classifier` → classifies: BOOK_TICKET | CHECK_PNR | CANCEL | STATUS | SMALLTALK
- `info_extractor` → extracts: origin, destination, date, class, passenger count, quota
- `clarification_requester` → asks follow-up if info is missing
- `train_searcher` → calls IRCTC Search Agent
- `train_selector` → presents options, waits for user choice
- `passenger_collector` → collects passenger name, age, ID proof
- `booking_executor` → triggers IRCTC Booking Agent
- `payment_initiator` → initiates payment link
- `confirmation_sender` → sends confirmation
- `error_handler` → graceful fallback

```mermaid
stateDiagram-v2
    [*] --> intentClassifier
    intentClassifier --> infoExtractor : BOOK_TICKET
    intentClassifier --> pnrChecker : CHECK_PNR
    intentClassifier --> clarificationRequester : SMALLTALK
    infoExtractor --> clarificationRequester : missing_info
    infoExtractor --> trainSearcher : info_complete
    clarificationRequester --> infoExtractor : user_responded
    trainSearcher --> trainSelector
    trainSelector --> passengerCollector : train_chosen
    passengerCollector --> bookingExecutor : passengers_ready
    bookingExecutor --> paymentInitiator
    paymentInitiator --> confirmationSender : payment_success
    confirmationSender --> [*]
```

- State is persisted in **Redis** (keyed by session ID) for mid-conversation resumption
- Key files: `src/graph/orchestrator.py`, `src/graph/nodes/`, `src/graph/edges.py`

---

### 5. Agent Pool (OpenAI Agents SDK)
**Why:** Each agent is a focused, tool-calling unit. OpenAI Agents SDK provides structured tool definitions, handoffs, and guardrails cleanly.

| Agent | Responsibility | Tools |
|---|---|---|
| `IntentClassifierAgent` | Classify user message intent | classify_intent() |
| `InfoExtractorAgent` | Extract travel entities from text | extract_entities() |
| `ClarificationAgent` | Generate follow-up questions | ask_question() |
| `IRCTCSearchAgent` | Search available trains | search_trains(), get_seat_availability() |
| `IRCTCBookingAgent` | Book ticket, manage PNR | book_ticket(), get_pnr_status() |
| `PaymentAgent` | Generate payment link, verify | create_payment_link(), verify_payment() |
| `NotificationAgent` | Send SMS/email confirmation | send_sms(), send_email() |
| `PNRStatusAgent` | Check existing booking status | fetch_pnr() |

- Each agent is a node or callable within the LangGraph graph
- Agents emit traces to **LangSmith** automatically via LangChain callbacks
- Agents are monitored by **AgentOps** for cost, latency, error rate per session

---

### 6. IRCTC Integration Service (Playwright Automation)

**Decision: Playwright browser automation for MVP**

RapidAPI IRCTC wrappers only expose read-only data (search, availability, PNR). Actual booking requires an authenticated IRCTC session — which no third-party API provides. Playwright automates the real IRCTC website (`irctc.co.in`) to perform end-to-end booking.

**Migration path:** Apply for the IRCTC Authorized Agent B2B API in parallel (takes 4–8 weeks). Once approved, swap `src/services/irctc/scraper.py` for `src/services/irctc/client.py` — all agent code above this layer stays unchanged.

---

**Two-layer architecture inside `src/services/irctc/`:**

```
src/services/irctc/
├── client.py       # Thin facade — agents call this. Delegates to scraper (now) or official API (later).
├── scraper.py      # Playwright automation — the actual IRCTC website interaction
├── cache.py        # Redis-backed cache for train search results (15 min TTL)
└── captcha.py      # 2Captcha / AntiCaptcha integration for IRCTC login captcha
```

**Why a facade (`client.py`):** All agents (`IRCTCSearchAgent`, `IRCTCBookingAgent`) import only `client.py`. When the official API is ready, only `client.py` changes — zero changes to agents or LangGraph nodes.

---

**Playwright automation flow:**

```mermaid
flowchart TD
    A["IRCTCBookingAgent\ncalls client.book_ticket()"] --> B["client.py\nfacade"]
    B --> C["scraper.py\nPlaywright AsyncSession"]
    C --> D["Navigate irctc.co.in/login"]
    D --> E["captcha.py\nsolve via 2Captcha API"]
    E --> F["Login with IRCTC credentials\nstore session cookies → BrowserState"]
    F --> G["Search train\nirctc.co.in/train-search"]
    G --> H["Select train + class\nfill passenger details"]
    H --> I["Proceed to payment page\nextract payment URL"]
    I --> J["Return payment URL to user\nvia voice response"]
    J --> K["User completes payment\nin mobile browser"]
    K --> L["IRCTC sends booking SMS\nAgent polls PNR status"]
```

---

**IRCTC session management (BrowserState):**

- One persistent Playwright `BrowserContext` per IRCTC user account (stored cookies/session)
- Session reused across bookings until it expires (IRCTC sessions last ~30 min)
- On expiry: re-login automatically, solve captcha again
- `BrowserState` (already in `src/models/browser.py`) tracks: `is_logged_in`, `irctc_session_token`, `session_expires_at`, `captcha_required`, `last_action`

---

**Captcha handling (`captcha.py`):**

- IRCTC login page shows an image captcha
- Send captcha image to **2Captcha API** → get solved text back (avg 10–15 seconds)
- Fallback: **AntiCaptcha** if 2Captcha fails
- Cost: ~$0.001 per captcha solve

---

**What RapidAPI is still used for:**

RapidAPI (`irctc1.p.rapidapi.com`) is still useful for the **read-only** layer — fast, cached train search and availability without spinning up a browser. Playwright is only invoked for the actual booking step.

| Operation | Source | Why |
|---|---|---|
| Train search | RapidAPI | Fast, no browser needed, cacheable |
| Seat availability | RapidAPI | Same |
| PNR status | RapidAPI | Lightweight poll |
| Book ticket | Playwright | Only booking requires authenticated session |
| Login / session | Playwright | Manages IRCTC session cookies |

---

**Key external dependencies:**

- `playwright>=1.44.0` (already in `pyproject.toml`)
- `2captcha-python` — add to `pyproject.toml`
- IRCTC user account credentials (one shared service account for MVP, per-user auth for production)
- RapidAPI key for search/availability (existing)

---

**Production migration path (when IRCTC Authorized Agent API is approved):**

1. Replace `scraper.py` internals with official API HTTP calls
2. Remove `captcha.py` dependency
3. Remove `BrowserState` from `SessionState` (or keep for other automation needs)
4. All agents, LangGraph nodes, and Kafka consumers are untouched

---

### 7. Kafka (Event Bus)
**Why:** Decouples long-running async tasks (booking confirmation, payment verification, SMS sending) from the real-time WebSocket conversation. Ensures durability — if the payment webhook arrives after the user disconnects, the event is still processed.

Topics:
- `user.intent.received` — raw transcription events
- `booking.initiated` — triggers booking worker
- `payment.requested` — triggers payment link generation
- `payment.confirmed` — webhook result, triggers confirmation
- `notification.send` — triggers SMS/email worker
- `booking.status.update` — PNR status polling results

Workers (Kafka consumers) run as separate GCP Cloud Run services.
Key files: `src/messaging/producer.py`, `src/messaging/consumers/`

---

### 8. Redis
**Why:** Low-latency shared state store. Conversation context must survive WebSocket reconnections and be accessible to all horizontally-scaled gateway instances.

Uses:
- **Session state:** Full LangGraph checkpoint (conversation turns, collected entities, current graph node) keyed by `session:{user_id}`
- **Train schedule cache:** Cache IRCTC search results for 15 minutes to reduce API calls
- **Rate limiting:** Per-user voice request limits
- **Pub/Sub:** Real-time event fan-out between gateway instances (e.g., when a Kafka worker completes a booking, it publishes to Redis → gateway pushes to the correct WebSocket)

---

### 9. LangSmith
**Why:** Observability for every LLM call — input/output, token usage, latency, errors. Critical for debugging agent misbehavior in production.

- All LangChain/LangGraph calls automatically traced via `LANGCHAIN_TRACING_V2=true`
- Custom tags per session for filtering user journeys
- Datasets created from real conversations for fine-tuning and evaluation

---

### 10. AgentOps
**Why:** Complements LangSmith with agent-level metrics (not just LLM calls) — session replays, multi-agent traces, cost attribution per agent.

- Initialized at session start with `agentops.init()`
- Each agent action recorded as an event
- Dashboard shows: agent success rate, average turns-to-booking, failure modes

---

### 11. Webhook Receiver Service
**Why:** External async callbacks (payment gateway, IRCTC status updates) arrive via HTTP POST. A dedicated receiver validates, acknowledges, and publishes to Kafka.

Incoming webhooks:
- **Payment gateway** (Razorpay/Stripe) → `POST /webhooks/payment`
- **IRCTC booking status** → `POST /webhooks/irctc`
- **SMS delivery** → `POST /webhooks/sms`

Key files: `src/webhooks/receiver.py`, `src/webhooks/validators.py`

---

### 12. GCP Deployment Architecture

```mermaid
flowchart TD
    subgraph gcp [GCP]
        CloudRun_GW["Cloud Run\n(API Gateway)"]
        CloudRun_Workers["Cloud Run\n(Kafka Workers)"]
        CloudRun_Webhooks["Cloud Run\n(Webhook Receiver)"]
        GKE_Kafka["GKE / Confluent Cloud\n(Kafka)"]
        MemoryStore["Cloud Memorystore\n(Redis)"]
        CloudSQL["Cloud SQL\n(Postgres)"]
        GCS["Cloud Storage\n(Audio files)"]
        PubSub["Cloud Pub/Sub\n(supplemental)"]
        CloudLogging["Cloud Logging\n+ Monitoring"]
    end
    CloudRun_GW --> MemoryStore
    CloudRun_GW --> GKE_Kafka
    CloudRun_Workers --> GKE_Kafka
    CloudRun_Workers --> CloudSQL
    CloudRun_Webhooks --> GKE_Kafka
    CloudRun_GW --> GCS
```

- **Cloud Run:** Auto-scaling, serverless containers for gateway, workers, webhook receiver
- **GKE (or Confluent Cloud):** Kafka cluster management
- **Cloud Memorystore:** Managed Redis
- **Cloud SQL (Postgres):** Persistent bookings, user profiles, conversation history
- **Cloud Storage:** Uploaded audio files (if storing for replay/debugging)
- **Cloud Logging + Monitoring:** Unified observability alongside LangSmith/AgentOps
- **Secret Manager:** API keys for OpenAI, IRCTC, payment gateway

---

## Complete Technology Mapping

| Technology | Role | Why This Tech |
|---|---|---|
| React Native | Mobile app | Cross-platform iOS+Android, Expo ecosystem |
| FastAPI | API Gateway | Async Python, native WebSocket, Pydantic validation |
| LangGraph | Agent orchestration graph | Stateful multi-turn conversation state machine |
| LangChain | Tool abstractions, memory | Integrations for IRCTC tools, Whisper, embeddings |
| OpenAI Agents SDK | Individual specialized agents | Structured tool-calling, handoffs, guardrails |
| Gemini Live (Vertex AI) | Bidirectional audio — STT + TTS | Single session replaces Whisper + TTS; native GCP, low latency, Indian accent support |
| Redis | Session state + cache | Sub-millisecond latency, WebSocket fan-out |
| Kafka | Async event streaming | Durable decoupling of booking/payment/notify flows |
| LangSmith | LLM call tracing | Debug LLM inputs/outputs, eval datasets |
| AgentOps | Agent-level monitoring | Session replay, cost per agent, success rates |
| Webhooks | Async external callbacks | Payment + IRCTC status updates |
| GCP Cloud Run | Service hosting | Serverless, auto-scale, per-request billing |
| GCP Cloud SQL | Persistent storage | ACID transactions for bookings |
| GCP Memorystore | Managed Redis | No ops overhead |
| GCP Secret Manager | Secrets | Secure API key management |

---

## Python Data Models (Pydantic)

All models live under `src/models/`. Pydantic v2 is used throughout for validation, serialization, and OpenAPI schema generation.

---

### Session State Hierarchy (Root Object)

`SessionState` is the single root object that is checkpointed to Redis on every LangGraph node transition. It owns all sub-states and is the single source of truth for one user's active conversation.

```
SessionState
│
├── User                    # Who is conversing
├── Conversation            # Full turn-by-turn history
├── Intent                  # Classified intent + extracted travel entities
│   └── TravelInfo          # from, to, date, class, quota, passenger count
├── SearchState             # Train search results (new — was missing from both)
│   └── list[Train]
│       └── list[SeatAvailability]
├── BookingRequest          # Passenger details + chosen train
│   └── list[PassengerDetails]
├── BookingResult           # PNR + confirmation after booking
├── BrowserState            # Playwright automation state for IRCTC
├── AgentState              # Currently active agent + tool call status
├── VoiceState              # Gemini Live session + audio buffer state
├── PaymentState            # Payment link + status
└── Metadata                # Trace IDs, timestamps, version
```

**Differences resolved vs. original proposal:**
- `SessionState` added as explicit root container (was implicit in `ConversationSession`)
- `Intent` promoted to a full object containing `TravelInfo` (was just an enum + separate class)
- `SearchState` added — captures train search results between search and booking confirmation (was missing from both)
- `BrowserState` added — Playwright automation context for IRCTC (was missing from mine)
- `AgentState` scoped specifically to the currently executing agent (mine was too broad as `ConversationGraphState`)
- `VoiceState` added — Gemini Live session handle and audio state (was missing from mine)
- `Metadata` added — observability IDs and timestamps (was missing from mine)

---

### WebSocket Message Envelope

```python
# src/models/ws.py
from enum import Enum
from pydantic import BaseModel, Field
from typing import Literal, Union
import uuid

class WSMessageType(str, Enum):
    AUDIO_CHUNK     = "audio_chunk"       # client → server: raw PCM audio
    TRANSCRIPT      = "transcript"        # server → client: real-time STT text
    AGENT_TEXT      = "agent_text"        # server → client: agent response text
    AUDIO_RESPONSE  = "audio_response"    # server → client: synthesized PCM audio
    BOOKING_CARD    = "booking_card"      # server → client: structured booking result UI card
    SESSION_START   = "session_start"     # bidirectional: session init handshake
    SESSION_END     = "session_end"       # bidirectional: teardown signal
    ERROR           = "error"             # server → client: error payload

class AudioChunkMessage(BaseModel):
    type: Literal[WSMessageType.AUDIO_CHUNK]
    session_id: str
    sequence: int                         # monotonic chunk index for ordering
    data: bytes                           # raw PCM 16kHz 16-bit mono
    is_final: bool = False                # true on voice activity end

class TranscriptMessage(BaseModel):
    type: Literal[WSMessageType.TRANSCRIPT]
    session_id: str
    text: str
    is_final: bool                        # partial vs confirmed transcription

class AgentTextMessage(BaseModel):
    type: Literal[WSMessageType.AGENT_TEXT]
    session_id: str
    text: str
    agent_name: str                       # which agent produced this
    turn_id: str = Field(default_factory=lambda: str(uuid.uuid4()))

class AudioResponseMessage(BaseModel):
    type: Literal[WSMessageType.AUDIO_RESPONSE]
    session_id: str
    turn_id: str
    data: bytes                           # synthesized PCM from Gemini Live
    sequence: int
    is_final: bool

class ErrorMessage(BaseModel):
    type: Literal[WSMessageType.ERROR]
    session_id: str
    code: str
    message: str
```

---

### User, Conversation & Session Root

```python
# src/models/session.py
from pydantic import BaseModel, EmailStr
from datetime import datetime

class User(BaseModel):
    user_id: str
    name: str
    email: EmailStr
    phone: str                                  # E.164 e.g. +919876543210
    preferred_language: str = "en-IN"
    saved_passengers: list["PassengerDetails"] = []
    created_at: datetime

class ConversationTurn(BaseModel):
    turn_id: str
    user_transcript: str
    agent_response: str
    intent_label: str | None = None
    agent_name: str
    latency_ms: int
    timestamp: datetime

class Conversation(BaseModel):
    turns: list[ConversationTurn] = []
    total_turns: int = 0

class VoiceState(BaseModel):
    gemini_session_id: str | None = None        # Gemini Live AsyncSession handle
    is_listening: bool = False                  # VAD — user currently speaking
    audio_buffer_ms: int = 0                    # buffered audio not yet sent
    turn_mode: str = "AUTO"                     # "AUTO" | "MANUAL" — barge-in setting
    last_audio_at: datetime | None = None

class AgentState(BaseModel):
    active_agent: str | None = None             # name of currently running agent
    current_graph_node: str = "intent_classifier"
    tool_calls_in_flight: list[str] = []        # tool names being awaited
    retry_count: int = 0
    last_error: str | None = None
    handoff_to: str | None = None               # next agent if handoff triggered

class Metadata(BaseModel):
    langsmith_run_id: str | None = None
    agentops_session_id: str | None = None
    gcp_trace_id: str | None = None
    app_version: str = "1.0.0"
    started_at: datetime
    last_active_at: datetime
    is_active: bool = True

class SessionState(BaseModel):
    """Root object — the single LangGraph state checkpointed to Redis."""
    session_id: str
    user: User
    conversation: Conversation = Conversation()
    intent: "Intent | None" = None
    search_state: "SearchState | None" = None
    booking_request: "BookingRequest | None" = None
    booking_result: "BookingResult | None" = None
    browser_state: "BrowserState | None" = None
    agent_state: AgentState = AgentState()
    voice_state: VoiceState = VoiceState()
    payment_state: "PaymentState | None" = None
    metadata: Metadata = Metadata()
```

---

### Train Search & Availability

```python
# src/models/train.py
from pydantic import BaseModel
from datetime import date, time
from enum import Enum

class TravelClass(str, Enum):
    SL  = "SL"    # Sleeper
    T2  = "2A"    # AC 2 Tier
    T3  = "3A"    # AC 3 Tier
    CC  = "CC"    # Chair Car
    FC  = "FC"    # First Class
    EC  = "EC"    # Executive Chair Car

class Quota(str, Enum):
    GN  = "GN"    # General
    TQ  = "TQ"    # Tatkal
    LD  = "LD"    # Ladies
    PT  = "PT"    # Premium Tatkal

class TrainSearchRequest(BaseModel):
    from_station: str                     # station code e.g. "NDLS"
    to_station: str                       # station code e.g. "CSTM"
    journey_date: date
    travel_class: TravelClass | None = None
    quota: Quota = Quota.GN
    passenger_count: int = 1

class SeatAvailability(BaseModel):
    travel_class: TravelClass
    quota: Quota
    available_seats: int
    fare: float
    status: str                           # "AVAILABLE", "WL 12", "RAC 4"

class Train(BaseModel):
    train_no: str
    train_name: str
    from_station: str
    to_station: str
    departure_time: time
    arrival_time: time
    duration_minutes: int
    runs_on: list[str]                    # ["Mon", "Wed", "Fri"]
    availability: list[SeatAvailability]

class TrainSearchResponse(BaseModel):
    request: TrainSearchRequest
    trains: list[Train]
    fetched_at: str                       # ISO timestamp
    source: str                           # "rapidapi" | "irctc_official"
```

---

### Train Search State (new — was missing from both)

```python
# src/models/search.py
from pydantic import BaseModel
from datetime import date, time

class SeatAvailability(BaseModel):
    travel_class: str                       # "SL" | "2A" | "3A" etc.
    quota: str
    available_seats: int
    fare: float
    status: str                             # "AVAILABLE" | "WL 12" | "RAC 4"

class Train(BaseModel):
    train_no: str
    train_name: str
    from_station: str
    to_station: str
    departure_time: time
    arrival_time: time
    duration_minutes: int
    runs_on: list[str]                      # ["Mon", "Wed", "Fri"]
    availability: list[SeatAvailability]

class SearchState(BaseModel):
    """Holds train search results between search and user selection."""
    results: list[Train] = []
    selected_train: Train | None = None     # set once user picks a train
    search_query: dict = {}                 # raw query params used
    fetched_at: str | None = None
    source: str = "rapidapi"               # "rapidapi" | "irctc_official"
```

---

### Passenger & Booking

```python
# src/models/booking.py
from pydantic import BaseModel
from datetime import date, datetime
from enum import Enum

class IDProofType(str, Enum):
    AADHAAR  = "aadhaar"
    PAN      = "pan"
    PASSPORT = "passport"
    VOTER_ID = "voter_id"
    DRIVING  = "driving_license"

class BerthPreference(str, Enum):
    LOWER      = "LB"
    MIDDLE     = "MB"
    UPPER      = "UB"
    SIDE_LOWER = "SL"
    SIDE_UPPER = "SU"
    NO_PREFERENCE = "NO"

class PassengerDetails(BaseModel):
    name: str
    age: int
    gender: str                             # "M" | "F" | "T"
    id_proof_type: IDProofType
    id_proof_number: str
    berth_preference: BerthPreference = BerthPreference.NO_PREFERENCE
    is_senior_citizen: bool = False

class BookingRequest(BaseModel):
    train_no: str
    journey_date: date
    from_station: str
    to_station: str
    travel_class: str
    quota: str
    passengers: list[PassengerDetails]      # nested — was missing from original hierarchy
    contact_mobile: str
    contact_email: str

class BookingStatus(str, Enum):
    INITIATED       = "initiated"
    PENDING_PAYMENT = "pending_payment"
    CONFIRMED       = "confirmed"
    WAITLISTED      = "waitlisted"
    FAILED          = "failed"
    CANCELLED       = "cancelled"

class BookingResult(BaseModel):            # renamed from BookingConfirmation
    booking_id: str
    pnr: str
    train_no: str
    train_name: str
    journey_date: date
    from_station: str
    to_station: str
    departure_time: str
    travel_class: str
    passengers: list[PassengerDetails]
    total_fare: float
    status: BookingStatus
    booked_at: datetime
    payment_ref: str | None = None
```

---

### Browser State (new — Playwright/IRCTC automation)

```python
# src/models/browser.py
from pydantic import BaseModel
from datetime import datetime

class BrowserState(BaseModel):
    """Tracks Playwright browser session state for IRCTC web automation."""
    is_logged_in: bool = False
    current_url: str | None = None
    irctc_session_token: str | None = None  # IRCTC login session cookie
    captcha_required: bool = False
    last_action: str | None = None          # e.g. "train_search" | "passenger_fill"
    error_screenshot_path: str | None = None  # GCS path if automation fails
    session_expires_at: datetime | None = None
```

---

### Payment State

```python
# src/models/payment.py
from pydantic import BaseModel
from datetime import datetime
from enum import Enum

class PaymentProvider(str, Enum):
    RAZORPAY = "razorpay"
    STRIPE   = "stripe"

class PaymentStatus(str, Enum):
    PENDING  = "pending"
    SUCCESS  = "success"
    FAILED   = "failed"
    REFUNDED = "refunded"

class PaymentState(BaseModel):           # renamed from PaymentRecord — now the session sub-state
    payment_id: str | None = None
    booking_id: str | None = None
    provider: PaymentProvider = PaymentProvider.RAZORPAY
    provider_payment_id: str | None = None   # Razorpay/Stripe payment ID
    amount: float | None = None
    currency: str = "INR"
    status: PaymentStatus = PaymentStatus.PENDING
    payment_link: str | None = None          # URL sent to user to complete payment
    paid_at: datetime | None = None
    created_at: datetime | None = None

class PaymentWebhookPayload(BaseModel):
    provider: PaymentProvider
    event: str                               # "payment.captured" | "payment.failed"
    payment_id: str
    booking_id: str
    amount: float
    signature: str                           # HMAC for verification
    raw_payload: dict                        # original provider payload
```

---

### Intent (full object with TravelInfo nested)

```python
# src/models/intent.py
from pydantic import BaseModel
from enum import Enum

class IntentLabel(str, Enum):
    BOOK_TICKET  = "book_ticket"
    CHECK_PNR    = "check_pnr"
    CANCEL       = "cancel"
    TRAIN_STATUS = "train_status"
    SMALLTALK    = "smalltalk"
    UNKNOWN      = "unknown"

class TravelInfo(BaseModel):
    """Extracted travel entities — populated incrementally by InfoExtractorAgent."""
    from_station: str | None = None         # IRCTC station code e.g. "NDLS"
    from_station_name: str | None = None    # Human-readable e.g. "New Delhi"
    to_station: str | None = None
    to_station_name: str | None = None
    journey_date: str | None = None         # ISO date string, validated once confirmed
    travel_class: str | None = None         # "SL" | "2A" | "3A" | "CC" etc.
    passenger_count: int | None = None
    quota: str = "GN"                       # defaults to General
    missing_fields: list[str] = []          # fields still needed before search

class Intent(BaseModel):
    label: IntentLabel = IntentLabel.UNKNOWN
    confidence: float = 0.0                 # 0.0–1.0 from classifier
    raw_text: str = ""                      # original user utterance
    travel_info: TravelInfo = TravelInfo()  # populated after InfoExtractor runs
```

---

### Kafka Event Envelopes

```python
# src/models/events.py
from pydantic import BaseModel
from datetime import datetime

class KafkaEvent(BaseModel):
    event_id: str
    topic: str
    session_id: str
    user_id: str
    payload: dict
    emitted_at: datetime

class BookingInitiatedEvent(KafkaEvent):
    topic: str = "booking.initiated"
    # payload contains BookingRequest dict

class PaymentRequestedEvent(KafkaEvent):
    topic: str = "payment.requested"
    # payload contains PaymentRequest dict

class PaymentConfirmedEvent(KafkaEvent):
    topic: str = "payment.confirmed"
    # payload contains PaymentRecord dict

class NotificationEvent(KafkaEvent):
    topic: str = "notification.send"
    # payload: { channel: "sms"|"email", recipient, template_id, variables }
```

---

## API Design

### Transport Overview

| Channel | Protocol | Purpose |
|---|---|---|
| `/ws/v1/session` | WebSocket | Real-time voice conversation (audio + transcript) |
| `/api/v1/*` | REST / HTTP | Auth, bookings CRUD, train search, PNR lookup |
| `/webhooks/*` | REST / HTTP POST | Inbound callbacks from payment gateway and IRCTC |

---

### WebSocket API — `/ws/v1/session`

**Connection:** `wss://<host>/ws/v1/session?token=<jwt>`

**Handshake flow:**
1. Client connects with JWT in query param (or `Authorization` header upgrade)
2. Server sends `session_start` message with `session_id`
3. Client streams `audio_chunk` messages
4. Server streams `transcript` (partial) → `transcript` (final) → `agent_text` → `audio_response` chunks
5. Client sends `session_end` to close cleanly

**Message types:** See `WSMessageType` Pydantic models above.

**Error handling:** Server sends `error` message and keeps connection alive for retry (unless fatal).

---

### REST API — Base path `/api/v1`

#### Auth

```
POST   /auth/token          Login → JWT access + refresh token
POST   /auth/refresh        Refresh access token
POST   /auth/logout         Revoke refresh token
```

Request — `POST /auth/token`:
```json
{ "phone": "+919876543210", "otp": "123456" }
```
Response:
```json
{ "access_token": "...", "refresh_token": "...", "expires_in": 3600 }
```

---

#### Sessions

```
GET    /sessions                        List user's conversation sessions
GET    /sessions/{session_id}           Get session detail + turn history
DELETE /sessions/{session_id}           End/archive session
GET    /sessions/{session_id}/turns     Paginated turn history
```

Response — `GET /sessions/{session_id}`:
```json
{
  "session_id": "ses_abc123",
  "started_at": "2026-06-26T12:00:00Z",
  "is_active": true,
  "current_node": "train_selector",
  "turns": [ { "turn_id": "...", "user_transcript": "...", "agent_response": "..." } ]
}
```

---

#### Train Search

```
GET    /trains/search                   Search available trains
GET    /trains/{train_no}/availability  Seat availability for a train on a date
GET    /stations/search?q={query}       Autocomplete station name → code
```

Request — `GET /trains/search`:
```
?from=NDLS&to=CSTM&date=2026-07-04&class=3A&quota=GN&passengers=2
```
Response — `TrainSearchResponse` model (see above)

---

#### Bookings

```
GET    /bookings                        List user's bookings (paginated)
GET    /bookings/{booking_id}           Booking detail
POST   /bookings                        Initiate booking (called by agent internally; exposed for direct API clients)
DELETE /bookings/{booking_id}           Request cancellation
GET    /bookings/{booking_id}/payment   Get payment link / status
```

Request — `POST /bookings` body: `BookingRequest` model
Response — `BookingConfirmation` model

---

#### PNR

```
GET    /pnr/{pnr_number}               Live PNR status from IRCTC
```

Response:
```json
{
  "pnr": "1234567890",
  "train_no": "12951",
  "train_name": "Mumbai Rajdhani",
  "journey_date": "2026-07-04",
  "from": "NDLS", "to": "BCT",
  "passengers": [
    { "name": "RAHUL S", "berth": "B3/42 LB", "status": "CNF" }
  ],
  "chart_prepared": false
}
```

---

#### User Profile

```
GET    /users/me                        Current user profile
PATCH  /users/me                        Update preferences / language
GET    /users/me/passengers             Saved passenger profiles
POST   /users/me/passengers             Add saved passenger
DELETE /users/me/passengers/{id}        Remove saved passenger
```

---

### Webhook API — Base path `/webhooks`

All webhook endpoints:
- Return `200 OK` immediately (acknowledge receipt)
- Validate HMAC signature in header before processing
- Publish validated payload to the appropriate Kafka topic
- Are idempotent (use `event_id` deduplication in Redis)

```
POST   /webhooks/payment               Payment gateway callback (Razorpay/Stripe)
POST   /webhooks/irctc                 IRCTC booking status update
POST   /webhooks/sms                   SMS delivery receipt
```

Request — `POST /webhooks/payment` (Razorpay example):
```json
{
  "event": "payment.captured",
  "payload": {
    "payment": {
      "entity": { "id": "pay_xxx", "amount": 150000, "notes": { "booking_id": "bk_123" } }
    }
  }
}
```
Headers: `X-Razorpay-Signature: <hmac-sha256>`

---

### Error Response Schema (all REST endpoints)

```json
{
  "error": {
    "code": "BOOKING_FAILED",
    "message": "No seats available in requested class",
    "detail": { "train_no": "12951", "class": "2A" },
    "request_id": "req_abc123"
  }
}
```

Standard HTTP status codes: `400` validation, `401` auth, `403` forbidden, `404` not found, `422` unprocessable entity, `429` rate limited, `500` internal.

---

## Repository Structure (Single Monolith)

Everything runs as **one FastAPI process**. Kafka consumers run as `asyncio` background tasks started at app startup. Webhook routes are mounted on the same app. Internally the code is organized into clean modules so any piece can be extracted into its own service later with minimal refactoring.

```
instant-ai-backend/
├── src/
│   ├── main.py                         # FastAPI app entrypoint — mounts all routers, starts background tasks
│   ├── config.py                       # Settings via pydantic-settings (reads .env)
│   │
│   ├── api/
│   │   ├── websocket_handler.py        # WS /ws/v1/session — voice session lifecycle
│   │   └── routes/
│   │       ├── auth.py                 # POST /auth/token, /auth/refresh, /auth/logout
│   │       ├── sessions.py             # GET/DELETE /sessions, /sessions/{id}/turns
│   │       ├── trains.py               # GET /trains/search, /trains/{no}/availability, /stations/search
│   │       ├── bookings.py             # GET/POST/DELETE /bookings, /bookings/{id}/payment
│   │       ├── pnr.py                  # GET /pnr/{pnr}
│   │       ├── users.py                # GET/PATCH /users/me, /users/me/passengers
│   │       └── webhooks.py             # POST /webhooks/payment, /webhooks/irctc, /webhooks/sms
│   │
│   ├── audio/
│   │   ├── gemini_live_session.py      # Gemini Live AsyncSession wrapper (one per user session)
│   │   └── audio_proxy.py             # Bidirectional PCM ↔ WebSocket bridge
│   │
│   ├── graph/
│   │   ├── orchestrator.py             # LangGraph graph definition + compilation
│   │   ├── edges.py                    # Conditional routing functions
│   │   └── nodes/
│   │       ├── intent_classifier.py
│   │       ├── info_extractor.py
│   │       ├── clarification.py
│   │       ├── train_searcher.py
│   │       ├── train_selector.py
│   │       ├── passenger_collector.py
│   │       ├── booking_executor.py
│   │       ├── payment_initiator.py
│   │       └── confirmation.py
│   │
│   ├── agents/
│   │   ├── intent_classifier.py        # OpenAI Agents SDK agent definitions
│   │   ├── info_extractor.py
│   │   ├── clarification.py
│   │   ├── irctc_search.py
│   │   ├── irctc_booking.py
│   │   ├── payment.py
│   │   ├── notification.py
│   │   └── pnr_status.py
│   │
│   ├── services/
│   │   ├── irctc/
│   │   │   ├── client.py               # IRCTC API adapter (RapidAPI or official)
│   │   │   └── cache.py                # Redis-backed 15-min train search cache
│   │   ├── payment/
│   │   │   └── razorpay.py             # Payment link creation + HMAC verification
│   │   └── notifications/
│   │       ├── sms.py                  # MSG91 / Twilio SMS
│   │       └── email.py                # SendGrid email
│   │
│   ├── messaging/
│   │   ├── producer.py                 # Kafka producer (shared async client)
│   │   ├── topics.py                   # Topic name constants
│   │   └── consumers/
│   │       ├── runner.py               # Starts all consumers as asyncio tasks on app startup
│   │       ├── booking_consumer.py     # Consumes booking.initiated → calls IRCTC booking
│   │       ├── payment_consumer.py     # Consumes payment.requested / payment.confirmed
│   │       └── notification_consumer.py # Consumes notification.send → SMS/email
│   │
│   ├── models/                         # All Pydantic models (see Data Models section)
│   │   ├── ws.py
│   │   ├── session.py
│   │   ├── train.py
│   │   ├── booking.py
│   │   ├── payment.py
│   │   ├── graph_state.py
│   │   └── events.py
│   │
│   ├── db/
│   │   ├── database.py                 # SQLAlchemy async engine + session factory
│   │   ├── migrations/                 # Alembic migrations
│   │   └── repositories/
│   │       ├── session_repo.py
│   │       ├── booking_repo.py
│   │       └── user_repo.py
│   │
│   ├── cache/
│   │   └── redis_client.py             # Shared async Redis connection (aioredis)
│   │
│   └── middleware/
│       ├── auth.py                     # JWT decode + user injection
│       └── rate_limit.py               # Per-user sliding window via Redis
│
├── infra/
│   ├── cloudrun.yaml                   # Single Cloud Run service manifest
│   ├── kafka-topics.yaml               # Topic definitions
│   └── docker-compose.yml              # Local dev: backend + Kafka + Redis + Postgres
│
├── Dockerfile
├── pyproject.toml
├── .env.example
└── README.md
```

---

### How Kafka Consumers Run (No Separate Process Needed)

Consumers start as `asyncio` background tasks when the FastAPI app boots via a lifespan handler — no separate worker process to manage:

```python
# src/main.py
from contextlib import asynccontextmanager
from src.messaging.consumers.runner import start_consumers

@asynccontextmanager
async def lifespan(app: FastAPI):
    await start_consumers()   # booking, payment, notification consumers start here
    yield
    # graceful shutdown on exit

app = FastAPI(lifespan=lifespan)
```

This means **one `docker run` command starts everything** — API, WebSocket, Kafka consumers, webhook receiver — with zero orchestration overhead.

---

### Dockerfile

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
RUN pip install .
COPY src/ ./src/
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

---

### Local Development

```yaml
# infra/docker-compose.yml
services:
  backend:
    build: .
    ports: ["8080:8080"]
    env_file: .env.example
    depends_on: [kafka, redis, postgres]

  kafka:
    image: confluentinc/cp-kafka:7.6.0
    ports: ["9092:9092"]

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]

  postgres:
    image: postgres:16
    ports: ["5432:5432"]
    environment:
      POSTGRES_DB: instantai
      POSTGRES_PASSWORD: localdev
```

**One command:** `docker compose up`

---

### GCP Cloud Run — Single Service

```yaml
# infra/cloudrun.yaml
apiVersion: serving.knative.dev/v1
kind: Service
metadata:
  name: instant-ai-backend
spec:
  template:
    metadata:
      annotations:
        autoscaling.knative.dev/minScale: "1"   # keep warm — voice WebSocket needs no cold start
        autoscaling.knative.dev/maxScale: "10"
    spec:
      containers:
        - image: gcr.io/PROJECT_ID/instant-ai-backend:latest
          ports:
            - containerPort: 8080
          resources:
            limits:
              cpu: "2"
              memory: "2Gi"
```

`minScale: "1"` keeps one instance always warm so WebSocket voice sessions connect instantly.

---

## IRCTC Integration Decision (Resolved)

**Approach: Playwright browser automation for MVP + RapidAPI for read-only operations**

- **Search / availability / PNR status** → RapidAPI wrapper (`irctc1.p.rapidapi.com`) — fast, no browser overhead, cacheable
- **Actual booking** → Playwright automation of `irctc.co.in` + 2Captcha for login captcha
- **Production path** → Apply for IRCTC Authorized Agent B2B API in parallel (4–8 week approval); swap in when ready with zero changes to agent code

**External accounts needed before building:**
- IRCTC user account (service account for MVP automation)
- 2Captcha account + API key (`TWO_CAPTCHA_API_KEY`)
- RapidAPI key (already planned)

Add to `.env.example`:
```
IRCTC_USERNAME=...
IRCTC_PASSWORD=...
TWO_CAPTCHA_API_KEY=...
```

---

## Phased Build Order

- **Phase 1:** Scaffold FastAPI gateway + LangGraph graph skeleton + React Native voice UI (WebSocket)
- **Phase 2:** Wire Gemini Live bidirectional audio session (STT + TTS) into the gateway + basic intent classification agent
- **Phase 3:** IRCTC search agent (RapidAPI — read-only) + train search + availability flow
- **Phase 4:** Playwright automation layer — IRCTC login, captcha solve, booking form, payment handoff + IRCTCBookingAgent
- **Phase 5:** Kafka workers + payment webhook + notification agent
- **Phase 6:** LangSmith + AgentOps instrumentation + GCP deployment