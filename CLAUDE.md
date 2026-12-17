# Plasma OLED Care

Mitigación de burn-in para pantallas OLED en KDE Plasma 6 (Wayland). Qt 6 / C++23 + QML, más un efecto scripted de KWin en JavaScript.

- Qué construir y en qué orden: [docs/SPEC.md](docs/SPEC.md). Trabaja una fase cada vez y cumple sus criterios antes de pasar a la siguiente.
- Por qué, con pruebas y fuentes: [docs/RESEARCH.md](docs/RESEARCH.md).

## Reglas de seguridad

- **Nunca cargues código sin probar en la sesión real.** Un fallo en un efecto C++ cierra la sesión del usuario. Usa siempre el KWin anidado.
- No ejecutes `kwin_wayland --replace`, ni escribas en el `~/.config/kwinrc` real, ni instales en `~/.local/share/kwin` sin permiso explícito.
- No instales paquetes ni uses `sudo`: pide al usuario que lo haga.
- No envíes comandos DDC/CI ni escribas en `/sys`.

## Comandos

Dependencias de compilación que faltaban en la máquina de desarrollo el 2026-12-17: `cmake`, `extra-cmake-modules`, `ninja`.

```bash
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug && cmake --build build
```

```bash
ctest --test-dir build --output-on-failure
```

Pruebas de concepto, funcionan sin CMake:

```bash
cd tests/nested && SCALE=1.5 EFFECT=../../spikes/effect-js ./run-nested.sh python3 check-js.py
```

`run-nested.sh` acepta `SCALE`, `WIDTH`, `HEIGHT`, `OUTPUTS`, `EFFECT`, `PLUGINS` y `KWIN_LOG`.

## Lo que no es obvio de KWin

Comprobado en KWin 6.8.4. Los detalles están en RESEARCH.md.

- Un efecto scripted **no tiene temporizadores ni `callDBus`**. El ritmo llega desde fuera con `reconfigureEffect`, que emite `effect.configChanged`.
- `effect.readConfig()` devuelve siempre el valor por defecto si falta `contents/config/main.xml`.
- `Effect.Translation` usa **píxeles de dispositivo**. Usa enteros y no dividas por la escala.
- `Effect.Brightness` actúa en luz lineal: 0.5 sobre blanco da 186, no 128.
- Un efecto scripted con animaciones vivas bloquea el *direct scanout*. Para liberarlo hay que cancelarlas, no ponerlas a 1.0.
- En C++, `ScreenPrePaintData::paint` llega vacío. El daño real está en `deviceRegion` de `paintScreen()`, y cubre ventanas enteras.
- Los plugins C++ solo cargan en la versión exacta de KWin con la que se compilaron.
- `BackendOutput::deviceOffset` no sirve para pixel shift: es para duplicar pantallas y no está en el protocolo Wayland.
- `KIdleTime` no permite ignorar inhibidores. Usa `ext_idle_notifier_v1` v2 directamente.
- El entorno se aísla **antes** de `dbus-run-session`; si no, los servicios activados se conectan a la sesión real.

## Convenciones

- Código, comentarios, commits y cadenas base en inglés; traducción al español con ki18n. La documentación de `docs/` va en español.
- Estilo de KDE Frameworks (`clang-format` de ECM). Cabeceras SPDX con `GPL-2.0-or-later`.
- La lógica va en el daemon. El efecto JS solo aplica parámetros y reacciona a ratón, foco y pantalla completa.
- Nada específico de un fabricante en el código: va en `data/panels.json`.
- Cada requisito (RF/RN) tiene una prueba. Si algo solo se puede comprobar en hardware real, dilo en lugar de darlo por hecho.
- Si la realidad contradice el spec, actualiza el spec en el mismo cambio.
