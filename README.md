# VoxIA · Avatar 3D en Tiempo Real (Gemini Live + Three.js + Sculta + Blender)

Avatar 3D corporativo de **VoxIA** ([VoxTi Labs](https://www.iaxti.cl/) · [SentryCore](https://sentry.voxtilabs.cl/)) con **sincronización labial en tiempo real (lip-sync)**, **ARKit 52 blendshapes**, **gesticulación corporal y de manos**, **integración directa con Gemini Live (`BidiGenerateContent`)** y un **video publicitario fluido a 30 fps** renderizado desde el runtime WebGL real.

## Arquitectura

```
┌──────────────────────────────────────────────────────────┐
│  Modelado 3D                                             │
│   • Sculta (CAD watertight, WASM) -> headset + ID badge  │
│   • Blender 4.5 LTS -> cabeza, cuerpo, cabello, ARKit 52 │
│     + esqueleto articulado (brazos, antebrazos, manos)   │
└─────────────────────────┬────────────────────────────────┘
                          ▼  assets/models/voxia_avatar.glb
┌──────────────────────────────────────────────────────────┐
│  Runtime Web (Vite + TypeScript + Three.js)              │
│   • GeminiLiveWsClient  -> WebSocket BidiGenerateContent │
│   • SpanishG2P (es-CL)  -> seseo, yeísmo y marcas        │
│   • StreamingAligner    -> alinea transcript + RMS PCM   │
│   • StreamingAudioPlayer-> AudioContext como reloj maestro│
│   • VisemeScheduler     -> coarticulación + barge-in     │
│   • BlendshapeMixer     -> capas separadas (emoción/boca)│
│   • BodyGestureController -> quaternions en espacio mundo│
└──────────────────────────────────────────────────────────┘
```

## Estructura del repositorio

- `assets/props/` — Scripts **Sculta** (`.sculta`), GLBs verificados watertight (`WT=ok NM=0 B=0`) y previews de estudio (`headset_assembly`, `badge_assembly`).
- `assets/blender/` — Proyecto editable `VoxIA_Avatar.blend` y renders de QA (neutral, 3/4, perfil, cuerpo completo, visemas `A`/`O`, sonrisa, parpadeo).
- `assets/models/` — `voxia_avatar.glb` (ARKit 52 + rig completo), `voxia_manifest.json` y `voxia_validation.json` (`status: PASS`, 52/52 canales).
- `assets/textures/` — Mapas PBR procedurales (piel con pecas y rubor, iris radial castaño, cabello castaño, sarga azul marino, pin VoxIA).
- `assets/audio/` — Locución española generada con Gemini TTS (`Aoede`, 24 kHz PCM16) y línea de tiempo de 716 visemas alineados (`voxti_promo_visemes.json`).
- `scripts/`
  - `build_props_sculta.mjs` — Genera y valida `headset_assembly.glb` y `badge_assembly.glb` con **sculta-3d**.
  - `generate_textures.py` — Genera texturas PBR de alta resolución con PIL + NumPy.
  - `build_voxia_avatar.py` — Construye el personaje completo en Blender 4.5, importa props de Sculta, esculpe ARKit 52 y exporta `.blend` + `.glb`.
  - `render_qa_sheet.py` — Renderiza vistas de QA desde Blender.
  - `test_gemini_live.py` — Prueba de humo WebSocket contra `models/gemini-2.5-flash-native-audio-latest`.
  - `generate_promo_audio.py` — Genera la voz del guión comercial de VoxTi Labs con Gemini TTS y realiza alineación acústica-fonética.
  - `render_promo_video.py` — Renderiza el video publicitario fluido (1280×720, 30 fps, H.264/AAC) directamente desde Three.js/Playwright hacia `ffmpeg`.
- `web/` — Aplicación interactiva en Three.js + TypeScript + Vite con soporte de chat por voz/texto en vivo con **Gemini Live**, modo demo publicitaria, presets de cámara, gestos manuales y telemetría.
- `output/voxia_voxti_labs_promo.mp4` — Video publicitario final sincronizado.

## Configuración rápida

> **Seguridad:** Ninguna API key está incluida en este repositorio. `.env` está en `.gitignore`.

1. Copia el ejemplo y agrega tu clave de Gemini:
   ```bash
   cp .env.example .env
   # Edita .env y coloca tu GEMINI_API_KEY
   ```

2. Inicia la aplicación web interactiva:
   ```bash
   cd web
   npm install
   npm run dev
   ```
   Abre `http://127.0.0.1:5173`. Desde el panel derecho puedes:
   - Hacer clic en **Conectar** para iniciar una sesión real de **Gemini Live** (el servidor Vite local lee `.env` vía `/api/runtime-config` sin incluir la clave en el bundle).
   - Usar **Micrófono** o escribir mensajes a VoxIA.
   - Reproducir la **Demo publicitaria VoxTi Labs** sincronizada con audio y subtítulos.
   - Probar encuadres, gestos de manos y expresiones faciales.

3. Ejecuta los tests unitarios y el build:
   ```bash
   cd web
   npm test
   npm run build
   ```

## Regeneración de assets (opcional)

```bash
# Props hard-surface en Sculta (requiere Node.js)
node scripts/build_props_sculta.mjs

# Texturas PBR
python scripts/generate_textures.py

# Modelo 3D + ARKit 52 en Blender 4.5 LTS
blender --background --python scripts/build_voxia_avatar.py

# Prueba Gemini Live WebSocket
python scripts/test_gemini_live.py

# Audio comercial + visemas alineados
python scripts/generate_promo_audio.py

# Video publicitario 1280x720 @ 30fps (requiere Playwright + ffmpeg)
python scripts/render_promo_video.py
```

## Validación incluida

- **Sculta (`--strict`)**: 16 piezas del headset + 5 piezas del badge verificadas `watertight: true`, `non_manifold_edges: 0`, `boundary_edges: 0`.
- **ARKit 52 (`validate_blendshapes.py`)**: `PASS` — 52/52 canales presentes en `CHAR_HEAD`, más blendshapes sincronizados en párpados (`CHAR_EYELID_L/R`), pestañas (`CHAR_LASH_L/R`), cejas (`CHAR_BROW_L/R`), dientes inferiores (`CHAR_TEETH_LOWER`) y lengua (`CHAR_TONGUE`).
- **Gemini Live WebSocket**: probado end-to-end contra `models/gemini-2.5-flash-native-audio-latest` recibiendo audio PCM16 a 24 kHz y `outputAudioTranscription`.
- **Tests Three.js (Vitest)**: 17/17 tests pasando (`VisemeScheduler`, `BlendshapeMixer`, `SpanishG2P`, `StreamingAligner`).

## Decisiones técnicas y limitaciones conocidas

- Se utiliza **Sculta** para piezas hard-surface CAD de precisión (headset con anillo/ondas cian y credencial corporativa) y **Blender 4.5** para el personaje orgánico, cabello, vestuario, rig esquelético y los 52 blendshapes ARKit (Sculta es un motor CAD poliédrico, no un escultor orgánico con blendshapes/rigging).
- Gemini Live (`BidiGenerateContent`) entrega transcripción textual sin timestamps fonémicos; `StreamingAligner` implementa un alineador híbrido cliente (cola `SpanishG2P` + envolvente RMS acústica por chunk) y marca explícitamente menor confianza cuando el audio llega antes que el delta textual.
- El reloj maestro es siempre `AudioContext.currentTime` para evitar deriva A/V y permitir interrupción (*barge-in*) inmediata.

## Licencia

Proyecto desarrollado para **VoxTi Labs** — [IAxTi](https://www.iaxti.cl/) · [SentryCore](https://sentry.voxtilabs.cl/).
