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

`cmake`, `extra-cmake-modules` y `ninja` ya están instalados en la máquina de desarrollo.

```bash
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug && cmake --build build
```

```bash
ctest --test-dir build --output-on-failure -j8      # -L nested: solo las de KWin anidado
```

Formato: `cmake --build build --target clang-format`. Al configurar, ECM genera `.clang-format` (no se versiona) e instala un hook de pre-commit.

Las pruebas anidadas también funcionan sin CMake:

```bash
cd tests/nested && SCALE=1.5 EFFECT=../../src/effect ./run-nested.sh ./check-panel.py
```

`run-nested.sh` acepta `SCALE`, `WIDTH`, `HEIGHT`, `OUTPUTS`, `EFFECT`, `EFFECT_ID`, `PLUGINS`, `PLASMA`, `KWIN_LOG` y `OLEDCARE_NESTED_TAG`.

- Cada ejecución tiene su caja (HOME, XDG, bus y socket propios): `ctest -j` es seguro. Solo pasan las variables de una lista blanca.
- Código 77: la prueba se omite porque falta algo en la máquina. ctest la muestra como *Skipped*, nunca como superada.
- `nested.leftovers` corre al final y falla si sobrevivió algún proceso de las cajas de ese build.
- Las pruebas en Python llaman a `harness.sandbox()`, que se niega a correr fuera de la caja.
- `fake_input.py` mueve el puntero del KWin anidado y se niega a usar otro socket. **Nunca inyectes entrada en la sesión real.**
- `panel.qml` y `window.qml` son un panel y una ventana de mentira que la prueba cambia en vivo con `update()`.
- `PLASMA=1` prepara la caja para un `plasmashell` real (`plasma.py`, pruebas `nested.plasma.*`). Todo lo que dependa de ocultarse, del desenfoque o de la sombra se prueba ahí: el panel de mentira no lo reproduce.
- Con `PLASMA=1` la caja no tiene red, ni bus del sistema, ni `kded6`, ni `kdeconnectd`. **No lo relajes**: `kdeconnectd` llega a la red local y `kded6` toca el hardware.
- Las pruebas con `plasmashell` comparan con un control (`Outputs` vacío), para distinguir un fallo nuestro de uno de Plasma.
- Una captura compone la escena y oculta que falte un repintado. Lo que deba llegar solo a la pantalla se comprueba en `check-idle.py`, que cuenta fotogramas.
- `daemon.py` arranca en la caja el `oledcared` y el `oledcarectl` de `OLEDCARE_BIN`, que ctest define. `PolicyAgent` hace de PowerDevil e `Inhibitor`, de `wayland_client.py`, es una ventana con inhibidor. **Nunca los ejecutes fuera de la caja**: escribirían en el `kwinrc` real.
- Las salidas `Virtual-N` no existen en `/sys`: `connect_monitor()` les da un EDID de `tests/unit/edid/` mediante `OLEDCARE_SYSFS_DRM`.
- `NO_GPU=1` oculta la GPU y no fuerza las animaciones: KWin no carga el efecto.
- `daemon-latency` mide tiempos y corre en serie. La medición larga de RN2: `OLEDCARE_SECONDS=600 OLEDCARE_INTERVAL=180 ./run-nested.sh ./check-daemon-wakeups.py`.
- Para simular movimiento real usa `shake()`: un solo `move()` no descubre carreras entre eventos.
- `suspendedclock.c` (con `LD_PRELOAD`) simula una máquina que se suspende.
- Las pruebas no usan el systemd de la sesión: ejecutan a mano lo que dice la unidad instalada.
- Los EDID de prueba no llevan números de serie reales: cámbialos y recalcula las sumas (`tests/unit/edid/README.md`).
- `check-idle.py` necesita las cabeceras de KWin para compilar el contador; sin ellas se omite.
- La CI (`.github/workflows/ci.yml`) corre en Docker, sin GPU: KWin usa llvmpipe y necesita `/dev/udmabuf` (`options: --device`). Compila y prueba como el usuario `tester`: como root fallan las pruebas que quitan el permiso de escritura a un fichero.
- Docker no deja a `bwrap` crear espacios de nombres: en la CI se omiten las 17 pruebas que lo usan (las de `plasmashell` real, `nested.effect.activities` y `nested.daemon-shortcut.keys`). Esas solo corren en local.
- `tests/packaging/check-package.sh <arch|fedora|ubuntu>` construye el paquete de `packaging/`; con un paquete como segundo argumento lo instala, lo comprueba y lo desinstala. La CI hace lo segundo en un contenedor nuevo, sin Plasma ni herramientas de compilación: ahí solo está lo que el paquete pide. Instala software como root: **solo corre en los contenedores de la CI** y se niega fuera de ella.
- Un icono copiado a `XDG_DATA_HOME/icons` con KWin ya en marcha no llega a la barra de título de una ventana, aunque `kiconfinder6` lo encuentre y se emita `KIconLoader.iconChanged`. Por eso las capturas de `docs/img/` muestran ahí el icono que el módulo tenía antes, `video-display`.
- La versión está escrita en `CMakeLists.txt` y en cinco ficheros más. Si no coinciden, la prueba `versions` dice cuáles.
- Un nombre de icono propio no puede empezar como uno del tema: para `plasma-oled-care`, KDE prueba `plasma-oled` y `plasma` en el tema en uso antes de mirar en `hicolor`, y Breeze tiene `plasma`. Compruébalo con `kiconfinder6`.
- `accessibility.py` lee la interfaz por AT-SPI. Fija el bus de accesibilidad de la caja y se niega a correr con `DISPLAY` o con otro bus: **nunca lo relajes**, manejaría tus programas reales. La caja no tiene systemd: `a11y.Registry()` arranca `at-spi2-registryd`. Los programas Qt solo publican su árbol con `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`.
- `nested.ui.orca` corre Orca en la caja y lee lo que diría en su registro (`--debug-file`). Orca arranca `speech-dispatcher` por su cuenta: la prueba lo impide con `DisableAutoSpawn` en el `speechd.conf` de la caja. **No lo quites**: hablaría por los altavoces.
- Las ventanas de la interfaz necesitan `ui.DESKTOP` (`XDG_CURRENT_DESKTOP=KDE`…): sin eso Qt no carga el tema de KDE y pierde colores, fuentes y estilo.
- Para capturas en otro idioma, el locale tiene que existir (`locale -a`): con uno que falte, nuestras cadenas salen en inglés aunque las de KDE se traduzcan. Las pruebas de interfaz corren con `LANGUAGE=en`, donde un dominio de traducción equivocado no se nota: eso lo vigila `nested.ui.spanish`, que se omite sin un locale español.
- Los servicios D-Bus que impiden arrancar `kded6` y `kdeconnectd` con `PLASMA=1` están en el `XDG_DATA_HOME` de la caja. **Nunca lo vacíes** antes de arrancar `plasmashell`: muévelo, como hace `check-plasma-launcher.py`.
- `nested.plasma.launcher.*` abre Kickoff con `activateLauncherMenu`, escribe con `fake_input.py` y lee los resultados por AT-SPI (rol `list item`).
- `ui.FakeNotifications` (`fakenotifications.py`) hace de servidor de notificaciones y pulsa sus botones con `set(invoke=…)`. Las teclas de un atajo global solo llegan con `PLASMA=1`: sin él, KWin arranca con `--no-global-shortcuts`.

## Lo que no es obvio de KWin

Comprobado en KWin 6.8.4. Los detalles están en RESEARCH.md.

- Un efecto scripted **no tiene temporizadores ni `callDBus`**. El ritmo llega desde fuera con `reconfigureEffect`, que emite `effect.configChanged`.
- `effect.readConfig()` devuelve siempre el valor por defecto si falta `contents/config/main.xml`.
- `Effect.Translation` usa **píxeles lógicos**. Calcula enteros de dispositivo y divídelos por la escala, o el texto sale borroso.
- `cancel()` y `redirect()` no repintan: llama a `effects.addRepaint()`.
- Lo que sobresale de una pantalla se dibuja en la contigua.
- `kwin_wayland --scale` no cambia la escala de la salida virtual, solo su tamaño. `run-nested.sh` la fija en `kwinoutputconfig.json` y la comprueba.
- En Wayland los diálogos son `normalWindow`. Usa `transientFor()`.
- `Effect.Brightness` actúa en luz lineal: 0.5 sobre blanco da 186, no 128.
- Un efecto scripted con animaciones vivas bloquea el *direct scanout*. Para liberarlo hay que cancelarlas, no ponerlas a 1.0.
- Una animación viva también obliga a KWin a seguir dibujando una ventana oculta. Escucha `windowHiddenChanged`, pero no las sueltes de golpe: `slidingpopups` aún está deslizando el panel y se vería a brillo completo.
- KWin no desenfoca una ventana trasladada sin `WindowForceBlurRole`, y `slidingpopups` y `slide` lo borran al acabar: hay que reponerlo con `windowDataChanged`.
- Un efecto scripted no puede limpiar al descargarse: las animaciones desaparecen, pero lo puesto con `setData()` se queda en la ventana.
- `effect.animationEnded` llega a JS siempre con id 0: no dice qué animación terminó.
- `org_kde_kwin_dpms` apaga todas las salidas juntas aunque se le pida una sola.
- KWin no pinta las ventanas de otra actividad aunque estén animadas: ahí un fundido no termina nunca.
- `--no-global-shortcuts` desactiva también los bordes de pantalla: un panel oculto no vuelve con el puntero. `org.kde.kglobalaccel` sigue en el bus, pero KWin no atiende las teclas.
- kglobalacceld vive dentro de `kwin_wayland`. En `kglobalaccel`, `shortcut(as)` solo responde con el identificador completo de cuatro textos; con dos devuelve una lista vacía.
- En C++, `ScreenPrePaintData::paint` llega vacío. El daño real está en `deviceRegion` de `paintScreen()`, y cubre ventanas enteras.
- Los plugins C++ solo cargan en la versión exacta de KWin con la que se compilaron.
- `BackendOutput::deviceOffset` no sirve para pixel shift: es para duplicar pantallas y no está en el protocolo Wayland.
- `KIdleTime` no permite ignorar inhibidores. Usa `ext_idle_notifier_v1` v2 directamente.
- `get_idle_notification` solo conoce los inhibidores de Wayland; los de D-Bus están en `ActiveInhibitions` de PowerDevil. Y si ya ha saltado, no avisa cuando aparece uno: hay que crear otra.
- `reconfigureEffect` no hace nada si el efecto no está cargado, pero este lee `kwinrc` al cargarse. KWin no avisa de que se ha cargado.
- `isEffectSupported` también da `false` si el efecto no está instalado: mira antes `listOfEffects`.
- `mouseChanged` llega con el puntero, los botones y los modificadores. Las demás teclas y los toques no llegan a ningún script.
- Al reiniciarse KWin, su socket sigue abierto: nunca esperes una respuesta de Wayland en el daemon (`wl_display_roundtrip`). Tampoco uses `wl_display_dispatch`: se bloquea si lo que llega es para un objeto ya destruido.
- `mouseChanged` también llega cuando KWin mueve el puntero porque su monitor ha desaparecido.
- El motor JS de Qt no tiene `flatMap` ni otras funciones posteriores a ES2016. Una excepción no detiene el efecto: `harness.finish()` falla si KWin registra alguna.
- `QTimer` no cuenta el tiempo suspendido. Para una hora concreta, usa `WallTimer`.
- El entorno se aísla **antes** de `dbus-run-session`; si no, los servicios activados se conectan a la sesión real.
- Sin `/dev/dri/renderD*`, el backend virtual compone con llvmpipe y **no carga el efecto JS** salvo con `KWIN_EFFECTS_FORCE_ANIMATIONS=1`. Tampoco carga `blur`, salvo que se pida con `loadEffect`.
- Con GPU, el backend virtual no admite `KWIN_COMPOSE=Q`: anuncia que sale y se queda colgado. Para simular una máquina sin GPU, oculta `/dev/dri` con `bwrap --dev-bind / / --tmpfs /dev/dri`.
- `kwin_wayland` tiene `cap_sys_nice`: su `/proc/PID/environ` no se puede leer. Reconócelo por sus argumentos.
- En un contenedor sin `CAP_SYS_NICE` (Docker, por defecto), `kwin_wayland` ni siquiera arranca: «Operation not permitted». La CI le quita la capacidad con `setcap -r`.
- Sin GPU, KWin 6.8 solo compone por software si puede abrir `/dev/udmabuf`. Con un `/dev` mínimo, como el de Docker, sale con «Found no render device!». Para reproducirlo: `bwrap --bind / / --dev /dev --proc /proc ./run-nested.sh ./check-isolation.py`.

## Lo que no es obvio de Plasma

Comprobado en Plasma 6.8.4.

- `org.kde.plasma.workspace.dbus` envuelve los valores que decodifica: un texto llega como objeto (compáralo con `String()`) y una lista de textos no es un `Array`. En `asyncCall` la clave es `iface` y la firma lleva paréntesis: `"(s)"`.
- `DBus.Properties` no decodifica `PropertiesChanged`: usa `GetAll` y un `SignalWatcher` sobre `org.freedesktop.DBus.Properties`.
- Un applet copiado con Plasma en marcha no aparece hasta el siguiente inicio de sesión; con `kpackagetool6`, al momento, pero solo si Plasma lleva más de 20 s en marcha (caché de KPackage).
- Un applet abierto no pasa a los iconos ocultos aunque su estado sea `Passive`: ciérralo antes de comprobarlo.
- Una notificación enviada antes de que arranque Plasma se pierde: la activación retiene la llamada hasta 60 s, pero D-Bus solo espera 25. Espera a que aparezca `org.freedesktop.Notifications`.
- El lanzador de aplicaciones busca módulos con `krunner_systemsettings`, que tampoco lee `externalmodules/`: fuera de las rutas de Qt hace falta una entrada en `applications/`.
- Un proceso lanzado desde una unidad de systemd hereda sus restricciones. Para abrir una ventana desde el daemon, `systemd-run --user`: con `MemoryDenyWriteExecute`, QML no puede compilar.
- Preferencias del sistema solo busca módulos en las rutas de plugins de Qt. Fuera de ellas, un `.desktop` en `externalmodules/` lo lista, y KService solo lo lanza si es ejecutable.

## Convenciones

- Código, comentarios, commits y cadenas base en inglés; traducción al español con ki18n. La documentación de `docs/` va en español, salvo `README.md` y la página pública (`docs/index.html`, `docs/img/`), en inglés.
- Las capturas de `docs/img/` salen de `tests/nested/capture-ui.py` (Breeze Dark y Ryoku Neon, `LANGUAGE=en`): si cambia un texto de la interfaz, repítelas en lugar de editarlas.
- Estilo de KDE Frameworks (`clang-format` de ECM). Cabeceras SPDX con `GPL-2.0-or-later`.
- La lógica va en el daemon. El efecto JS solo aplica parámetros y reacciona a ratón, foco y pantalla completa.
- Nada específico de un fabricante en el código: va en `data/panels.json`.
- Los textos para el usuario van con `i18n()`. Al cambiarlos, actualiza `po/es` como explica `Messages.sh`. Los registros del daemon, solo en inglés.
- Cada requisito (RF/RN) tiene una prueba. Si algo solo se puede comprobar en hardware real, dilo en lugar de darlo por hecho.
- Si la realidad contradice el spec, actualiza el spec en el mismo cambio.
