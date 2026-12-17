# Plasma OLED Care: especificación

Estado: borrador listo para implementar. Fecha: 2026-12-17.
Las pruebas y fuentes que respaldan cada decisión están en [RESEARCH.md](RESEARCH.md).

## 1. Objetivo

Reducir el desgaste desigual (burn-in) de cualquier pantalla OLED usada con KDE Plasma 6 en Wayland, sea portátil o monitor externo, de cualquier marca y con cualquier GPU.

El burn-in no se repara por software. Se retrasa de tres formas, y todo el producto se apoya en ellas:

1. **Emitir menos luz** donde el contenido es estático (paneles, zonas fijas).
2. **Repartir el desgaste** moviendo los bordes del contenido estático.
3. **Apagar o atenuar antes** cuando nadie está mirando.

### Principios

- **Genérico.** Ninguna función depende de ASUS, de un modelo de panel ni de una GPU. Lo específico va en datos, no en código.
- **Invisible.** Cero fotogramas extra en reposo, sin penalizar juegos ni vídeo a pantalla completa.
- **Reversible.** Al desactivar, desinstalar o fallar, la pantalla vuelve a su estado normal.
- **Honesto.** La interfaz no promete reparar paneles ni muestra cifras de "salud" que no pueda medir.

## 2. Alcance

### Equivalencia con ASUS OLED Care

| Función de ASUS | Aquí | Fase |
|---|---|---|
| Taskbar detection / ocultar y transparentar barra | Atenuado de paneles con restauración al pasar el ratón; auditoría de auto-ocultado | 1, 3 |
| Pixel Shift | Desplazamiento orbital de paneles | 1, 2 |
| Target mode | Atenuado de ventanas sin foco | 1 |
| Screen dimming / Screen Saver | Guardia estática por inactividad; PowerDevil ya cubre atenuar y apagar | 2 |
| Adjust Logo Brightness / Boundary detection | Detección de zonas estáticas y atenuado regional | 5, 6 |
| Pixel Refresh | Recordatorio de descanso del panel, no un salvapantallas de "limpieza" | 3 |
| Global dimming, Uniform brightness | No: son funciones del firmware del monitor | - |
| Sensor de proximidad | No: requiere hardware | - |

### Fuera de alcance

- Sesiones X11 y otros compositores.
- Lanzar el ciclo de compensación del firmware. No hay interfaz estándar; los códigos DDC/CI de fabricante son un riesgo para el hardware.
- Reimplementar el atenuado y apagado por inactividad de PowerDevil. Solo se audita su configuración.
- Atenuado sin parpadeo (PWM). Es comodidad visual, no burn-in.

## 3. Decisiones

| # | Decisión | Motivo |
|---|---|---|
| D1 | **Qt 6 / C++23 + QML**, no Rust | Los plugins de KWin y los módulos de Preferencias del sistema son C++/Qt. Con Rust harían falta dos lenguajes y un puente. |
| D2 | **Núcleo sin ABI de KWin**: daemon Qt + efecto *scripted* | KWin rechaza plugins C++ compilados para otra versión exacta. Un efecto scripted no se compila y sobrevive a las actualizaciones. |
| D3 | El efecto scripted es **JavaScript** | KWin solo admite ese lenguaje para este tipo de efecto. Es un archivo pequeño; toda la lógica vive en el daemon. |
| D4 | **Plugin C++ opcional** (`sense`) solo para lo que JS no puede hacer | Leer píxeles y atenuar regiones. Si falta o no coincide la versión, el núcleo sigue funcionando entero. |
| D5 | El pixel shift afecta a **paneles**, no a toda la pantalla | Son lo más estático. Desplazar toda la pantalla desalinea el cursor, descubre bordes y obliga a repintar más. Queda como experimento (fase 6). |
| D6 | Detección de OLED **por capas y con confirmación** | No existe una señal fiable universal: hay paneles OLED que ni el driver ni el EDID declaran. |
| D7 | Licencia **GPL-2.0-or-later** | Compatible con KWin y deja abierta la puerta a proponerlo a KDE. |
| D8 | Versión mínima: Plasma 6.6 para el núcleo, 6.8 para `sense` | Solo 6.8.4 está verificada. La 6.6 es un objetivo que debe confirmar la CI. |

## 4. Arquitectura

```text
 Preferencias (KCM QML)   Applet de bandeja   oledcarectl
            \                   |                /
             +------- D-Bus de sesión ----------+
                            |
                   oledcared (Qt/C++)
     detección · inactividad · ritmo · auditoría · estado
                            |
        escribe kwinrc [Effect-oledcare] + reconfigureEffect
                            |
      +---------------- KWin ------------------------+
      |  efecto "oledcare" (JS)                      |
      |  atenuar paneles, hover, shift, target mode  |
      |                                              |
      |  plugin "oledcare_sense" (C++, opcional)     |
      |  muestreo, zonas estáticas, atenuado regional|
      +----------------------------------------------+
```

### Componentes

**`oledcared`**: servicio de usuario systemd, `QGuiApplication` sin ventanas. Decide la política: qué salidas son OLED, en qué etapa de inactividad está la sesión y cuándo avanza el desplazamiento.

**Efecto `oledcare`**: solo ejecuta. Recibe parámetros ya resueltos y reacciona a lo que exige respuesta inmediata: ratón sobre el panel, foco y pantalla completa.

**`kcm_oledcare`**: módulo QML (Kirigami) en Preferencias del sistema, sección Pantalla.

**Applet**: estado, pausa temporal y acceso a la configuración.

**`oledcarectl`**: las mismas operaciones por terminal. Es también la vía de prueba automática.

**`oledcare_sense`**: paquete aparte, ligado a la versión de KWin.

### Contrato daemon → efecto

- El efecto JS **no tiene temporizadores ni D-Bus**. Todo ritmo externo le llega con `org.kde.kwin.Effects.reconfigureEffect("oledcare")`, que emite `effect.configChanged`.
- El daemon es el único que escribe `kwinrc [Effect-oledcare]`. La política del usuario vive en `plasmaoledcarerc`.
- El paso del desplazamiento se calcula en el efecto con `Date.now()` e intervalo, así un tic no escribe en disco.
- El esquema `contents/config/main.xml` es obligatorio. Sin él, `readConfig` devuelve siempre el valor por defecto.
- Antes de descargar el efecto hay que vaciar `Outputs` y llamar a `reconfigureEffect`. Un efecto scripted no puede limpiar al salir: si se descarga con el panel desplazado, deja puesto `WindowForceBlurRole`. No se nota, y desaparece al volver a cargarlo, al ocultarse el panel o al cambiar de escritorio.

| Clave en `[Effect-oledcare]` | Tipo | Por defecto | Significado |
|---|---|---|---|
| `Outputs` | String | vacío | Conectores OLED separados por comas, p. ej. `eDP-1,DP-2`. Vacío: no actuar |
| `PanelDim`, `TargetDim` | Double | 0.6, 0.5 | Factor de luz lineal entre 0 y 1; 1.0 = sin cambio |
| `HoverRestore`, `ShiftEnabled`, `TargetMode` | Bool | sí, sí, no | Activadores |
| `FadeMs`, `HoverLeaveDelayMs` | Int | 150, 1500 | Duración de todos los fundidos y espera al salir del panel |
| `ShiftAmplitude`, `ShiftIntervalSec` | Int | 4, 180 | Píxeles de dispositivo (máximo 8) y segundos por paso |
| `ShiftStepOverride` | Int | -1 | -1 normal; >= 0 fija el paso, para pruebas |
| `PrioritizeFullScreen` | Bool | no | "Priorizar rendimiento en juegos" (RF5) |
| `Stage` | Int | 0 | 0 activo, 1 guardia estática, 2 en pausa |
| `GuardPanelDim`, `GuardScreenDim` | Double | 0.2, 0.7 | Factores de la guardia estática (RF4). El daemon escribe 1.0 en `GuardScreenDim` mientras haya inhibidores |

El esquema del efecto solo declara las claves que ya lee. `FadeMs` es literal: no lo escala la velocidad de animación de Plasma, porque el daemon ya entrega parámetros resueltos.

### API D-Bus

Servicio `org.plasmaoledcare.Daemon`, objeto `/Daemon`, interfaz `org.plasmaoledcare.Daemon1`.

| Miembro | Firma | Uso |
|---|---|---|
| `Stage`, `Enabled`, `PausedUntil` | propiedades `i`, `b`, `x` | Estado |
| `Outputs` | propiedad `aa{sv}` | `uuid`, `connector`, `label`, `type`, `source`, `confirmed` |
| `SenseAvailable` | propiedad `b` | Plugin cargado y compatible |
| `Pause(u segundos)`, `Resume()` | métodos | 0 segundos = hasta reanudar |
| `SetOutputType(s uuid, s tipo)` | método | `oled`, `lcd` o `auto` |
| `Audit()` → `aa{sv}`, `ApplyFix(s id)` | métodos | Auditoría de ajustes |
| `Reset()` | método | Devuelve la pantalla a su estado normal |

## 5. Detección de OLED

Se evalúa en orden y gana la primera respuesta. El resultado se guarda por identidad del monitor (hash del EDID), no por conector, porque los conectores se renumeran.

1. **Elección del usuario.**
2. **Propiedad DRM `panel_type`** del conector: `OLED` o `LCD`. `unknown` o ausente pasa a la siguiente capa.
3. **DisplayID 2.x** dentro del EDID: campo de tecnología del dispositivo.
4. **Base de modelos** `data/panels.json`, ampliable por la comunidad. Ejemplo: el descriptor de texto `ATNA*` de los paneles OLED de portátil de Samsung. Resultado: "probable".
5. **Desconocido.**

Comportamiento:

- Capas 1 a 3: se protege directamente.
- Capa 4: se protege y se muestra una notificación única: "Parece que esta pantalla es OLED. ¿Es correcto?".
- Capa 5: no se protege. El KCM muestra "Tipo desconocido" con un selector.
- Conectar o desconectar monitores reevalúa las salidas sin reiniciar nada.
- Se lee de `/sys/class/drm/*/edid` y de libdrm como usuario normal. Nunca se pide root.

## 6. Requisitos funcionales

Los valores por defecto son decisiones de diseño, no resultados medidos. Deben poder cambiarse.

### RF1. Atenuado de paneles

- Aplica `Effect.Brightness` persistente a las ventanas `dock` de las salidas OLED. Por defecto `0.6`.
- Al entrar el puntero en el panel, brillo completo en 150 ms. Al salir, vuelve a atenuarse tras 1500 ms (`delay` de la animación). Volver antes lo cancela.
- Con el puntero quieto sobre el panel, sigue a brillo completo. De ese caso se ocupa la guardia estática (RF4).
- Los menús y ventanas emergentes del panel no se atenúan.
- Si el panel se oculta (`autohide`, `dodgewindows`), el efecto suelta sus animaciones para que KWin deje de dibujarlo. Las mantiene solo mientras el panel se desliza hacia fuera, y al reaparecer lo atenúa desde el primer fotograma: nunca se ve a brillo completo.
- En un panel translúcido solo se atenúa lo que dibuja el panel. El fondo desenfocado que se ve a través de él conserva su brillo.

### RF2. Desplazamiento de paneles

- Desplazamientos de **píxeles de dispositivo enteros**, sin transición: las posiciones intermedias emborronan el texto. `Effect.Translation` espera píxeles lógicos, así que el efecto divide por la escala de la salida.
- Amplitud 4 px e intervalo 180 s por defecto.
- En el eje perpendicular al borde de pantalla donde está anclado, el panel solo se mueve **hacia fuera**, para no dejar una franja de fondo. Recortar hasta 4 px es aceptable.
- A lo largo del borde se mueve en los dos sentidos. Un panel de lado a lado descubre por eso hasta 4 px de fondo en uno de sus **extremos**: es inevitable si se desplaza.
- El panel no se asoma a una pantalla contigua: hacia ese lado no se mueve. KWin dibujaría ahí la parte que sobresale.
- Recorre en serpentina la rejilla de desplazamientos y vuelve por el mismo camino, así cada paso mueve 1 px en un eje. Con amplitud `A`, el paso 0 es `(-A, 0)` (a lo largo, hacia fuera); cada fila recorre de `-A` a `A` y la siguiente, un píxel más afuera, vuelve. Con `A = 4` son 45 posiciones y 88 pasos: unas 4 h 24 min por ciclo.
- Paso = `floor(segundos desde 1970 / ShiftIntervalSec)`. Sin daemon, el panel solo avanza cuando algo llama a `reconfigureEffect` o cambia una ventana.
- El área de clic no se mueve. Con 4 px físicos es imperceptible; por eso la amplitud máxima es 8.
- El desenfoque del fondo acompaña al panel. KWin lo apaga en las ventanas desplazadas, así que el efecto pone `WindowForceBlurRole` mientras hay desplazamiento, y lo repone cuando otro efecto de KWin lo borra.

### RF3. Target mode

- Atenúa las ventanas normales sin foco en salidas OLED. Desactivado por defecto; factor `0.5`.
- No atenúa los diálogos de la ventana activa ni las ventanas a pantalla completa.
- En Wayland KWin clasifica los diálogos como ventanas normales, así que se reconocen por su ventana madre (`transientFor`). Si el foco está en un diálogo, su ventana madre sí se atenúa.

### RF4. Guardia estática

- Cubre el hueco que deja PowerDevil: una app que inhibe el apagado mantiene la pantalla encendida y fija durante horas.
- Usa `ext_idle_notifier_v1` versión 2, `get_input_idle_notification`, que ignora inhibidores. `KIdleTime` no ofrece esa opción.
- Tras 5 min sin entrada: los paneles bajan a `0.2`, aunque haya inhibidores.
- Si además no hay inhibidores activos, toda la pantalla baja a `0.7`.
- "Toda la pantalla" es todo lo que se ve en la salida: ventanas, escritorio, menús y notificaciones. Los paneles bajan aunque el puntero esté encima. Lo que aparece durante la guardia sale ya atenuado.
- Cualquier entrada restaura en menos de 200 ms. El efecto restaura por sí mismo al recibir `mouseChanged`, sin esperar al daemon. No ve el teclado ni la pantalla táctil: ahí restaura el daemon.
- Para cumplir esos 200 ms, los fundidos de la guardia duran 100 ms como mucho, aunque `FadeMs` sea mayor.
- El efecto solo entra en guardia cuando ve a `Stage` **pasar** a 1. Si la encuentra ya en 1, porque la acaba de terminar el puntero o porque se acaba de cargar, no atenúa.
- RF5 manda: en una salida con una ventana a pantalla completa visible, la guardia no actúa.

### RF5. Pantalla completa

- Con una ventana a pantalla completa visible, el efecto **cancela** todas sus animaciones en esa salida; no basta con poner el factor a 1.0.
- Vale para todo lo que hace el efecto, también para la guardia estática (RF4).
- "Visible" significa por encima de los paneles. Si pierde el foco, KWin la coloca debajo: el panel vuelve a verse y recupera su protección. Tampoco cuenta minimizada, en otro escritorio virtual o al mostrar el escritorio.
- Motivo: un efecto scripted con animaciones vivas bloquea el *direct scanout*, lo que perjudica latencia y consumo.
- Si hay otra salida OLED con panel visible, se mantiene su protección salvo que el usuario active "Priorizar rendimiento en juegos" (`PrioritizeFullScreen`): entonces una ventana a pantalla completa en cualquier salida cancela todo.

### RF6. Auditoría de ajustes

Lista recomendaciones con su estado y un botón por arreglo. **Nunca cambia nada sin pulsarlo.**

| ID | Comprobación | Arreglo |
|---|---|---|
| `screen-off` | Apagado de pantalla desactivado o mayor de 10 min, por perfil de energía | 5 min |
| `panel-autohide` | Panel siempre visible en una salida OLED | Auto-ocultar o esquivar ventanas |
| `dark-theme` | Esquema de color claro | Esquema oscuro equivalente |
| `brightness` | Brillo medio del último día mayor del 80 % | Solo consejo |
| `panel-rest` | Más de 8 h de pantalla encendida sin 10 min apagada | Botón "Apagar pantalla ahora" |

`panel-rest` explica que muchos paneles ejecutan su compensación con la pantalla apagada. No afirma que nuestro software la ejecute.

### RF7. Pausa

Desde el applet, la CLI y un atajo global: 15 min, 1 h o hasta reanudar. Pensado para trabajo con color.

### RF8. Muestreo y mapa de desgaste (`sense`)

- Reduce cada salida OLED a una rejilla de 160 celdas de ancho, con alto proporcional, y la lee de forma **asíncrona** (PBO) cada 60 s.
- Una celda es estática si su luminancia varía menos de un umbral durante N muestras. **No** se usa la región de daño: llega por ventana entera y un icono que parpadea marcaría todo el panel.
- Si la pantalla no ha cambiado desde la última muestra, se reutiliza esa muestra. Si cambió después y ya está quieta, se fuerza **un** repintado para no acumular con un dato obsoleto.
- Desgaste acumulado por celda y canal: `D += (L · B)^γ · Δt`, con `L` luz lineal, `B` brillo de la salida y `γ = 1.5` configurable. Es un índice **relativo** y así se presenta; `γ` es una hipótesis.
- Privacidad: solo se guarda el acumulado, en `~/.local/share/plasma-oled-care/`, con permisos 0600. Nunca se escriben muestras individuales ni se muestrea la pantalla de bloqueo.

### RF9. Atenuado regional (`sense`, experimental)

- Atenúa las zonas estáticas brillantes con una máscara suavizada, sin bordes visibles y con transición de al menos 10 s.
- No actúa sobre la ventana activa salvo que el usuario lo permita.

## 7. Requisitos no funcionales

| ID | Requisito | Cómo se comprueba |
|---|---|---|
| RN1 | 0 fotogramas extra en reposo, fuera de las transiciones y del repintado único de RF8 | `tests/nested/check-idle.py`, con un contador de fotogramas |
| RN2 | El daemon despierta como mucho 1 vez por intervalo de desplazamiento | `strace -c` o `powertop` durante 10 min |
| RN3 | Muestreo < 2 ms de CPU en el hilo de KWin a 3840x2400 | Temporizador interno, en GPU integrada |
| RN4 | Si el daemon muere, la pantalla se restaura | `ExecStopPost=oledcarectl reset`; prueba con `kill -9` |
| RN5 | Si KWin se reinicia, el estado se reaplica | Vigilar `org.kde.KWin` en D-Bus |
| RN6 | Texto nítido a escalas 1, 1.25, 1.5 y 2 | `tests/nested/check-panel.py` y `check-rescale.py` |
| RN7 | Sin red, sin telemetría y sin root | Revisión y `systemd-analyze --user security` |
| RN8 | Desinstalar no deja claves ni efectos cargados | Prueba de empaquetado |
| RN9 | Interfaz traducible con ki18n; inglés y español desde la 1.0 | Revisión |

## 8. Fases

Cada fase termina con sus criterios cumplidos y el proyecto utilizable. No se empieza la siguiente sin ello.

### Fase 0. Esqueleto

CMake + ECM, estructura de carpetas, banco de pruebas en `tests/nested/` a partir de las pruebas de concepto, `clang-format` de KDE y CI.

- [x] `cmake -B build -G Ninja && cmake --build build && ctest --test-dir build` funciona en un clon limpio.
- [x] Las pruebas anidadas se ejecutan con `ctest` sin tocar la sesión real ni dejar procesos.

Comprobado el 2026-12-17 en un clon limpio, en serie y con `-j8`, con la GPU y sin ella (llvmpipe). El workflow de CI todavía no se ha ejecutado en GitHub: el repositorio no tiene remoto.

### Fase 1. Efecto JS

RF1, RF2, RF3 y RF5, configurables a mano en `kwinrc`.

- [x] Panel atenuado al factor exacto en luz lineal (tolerancia ±2 de 255).
- [x] Hover restaura y, al salir, vuelve a atenuar.
- [x] Desplazamiento nítido en las cuatro escalas y con el panel en los cuatro bordes; sin franja en el borde anclado.
- [x] Con dos salidas, solo cambia la incluida en `Outputs`.
- [x] Con ventana a pantalla completa, el efecto deja de figurar en `activeEffects`.
- [x] 0 fotogramas en 10 s de reposo.
- [x] Con un panel real de `plasmashell`, flotante y acoplado, a escalas 1 y 1.5, en los cuatro modos (`none`, `autohide`, `dodgewindows`, `windowsgobelow`): se atenúa, se desplaza y conserva el desenfoque y la sombra; al ocultarse no queda en pantalla ni con animaciones vivas, y ni al ocultarse ni al reaparecer se ve a brillo completo.

Comprobado el 2026-12-17 en KWin anidado, con la GPU y sin ella (llvmpipe). Cada prueba se ha visto fallar rompiendo el efecto a propósito. **Sin comprobar**, porque exige hardware real: que cancelar las animaciones recupera el *direct scanout*.

### Fase 2. Daemon y CLI

Detección completa, guardia estática (RF4), ritmo, pausa, API D-Bus, `oledcarectl` y unidad systemd.

- [ ] Pruebas unitarias de detección con EDID reales: OLED declarado, OLED sin declarar (`ATNA60YV02`), LCD y EDID corrupto.
- [ ] La guardia salta con un inhibidor activo y se restaura con la entrada.
- [ ] `kill -9` al daemon deja la pantalla normal; reiniciar KWin reaplica el estado.
- [ ] Sin aceleración gráfica, el daemon detecta que KWin no carga el efecto y lo publica en la API D-Bus y en `oledcarectl`.

KWin no carga efectos scripted cuando compone por software (llvmpipe), y no avisa: la composición sigue activa y el efecto figura en la lista. La señal es que `org.kde.kwin.Effects.isEffectSupported("oledcare")` devuelve `false`. La prueba puede ocultar `/dev/dri` al KWin anidado y definir `KWIN_EFFECTS_FORCE_ANIMATIONS=0`.

### Fase 3. Interfaz

KCM, applet, auditoría (RF6) y notificación de confirmación.

- [ ] Todo lo que hace la CLI se puede hacer desde el KCM, y los cambios se ven al momento.
- [ ] Ningún arreglo se aplica sin pulsarlo, y cada uno indica qué cambia.
- [ ] Utilizable solo con teclado y con lector de pantalla.
- [ ] Sin aceleración gráfica, el KCM explica que la protección no puede actuar y por qué, en lugar de mostrarla como activa.

### Fase 4. Publicación 1.0

PKGBUILD, RPM y DEB; README con capturas; validación en hardware real.

- [ ] Instalación y desinstalación limpias en Arch, Fedora y Kubuntu.
- [ ] Probado en al menos un portátil y un monitor externo OLED, y en GPU Intel, AMD y NVIDIA.
- [ ] *Direct scanout* verificado en un juego a pantalla completa.

### Fase 5. Plugin `sense`

RF8 y visualización del mapa en el KCM.

- [ ] Con un patrón conocido (franja blanca fija y vídeo en movimiento), identifica como estática solo la franja.
- [ ] Cumple RN3 en GPU integrada.
- [ ] Con el plugin ausente o de otra versión, el núcleo funciona y el KCM lo explica.

### Fase 6. Experimental

RF9 y desplazamiento de pantalla completa. Requieren evaluación propia antes de activarse por defecto.

## 9. Estructura del repositorio

```text
CMakeLists.txt
CLAUDE.md
REUSE.toml       licencia de los ficheros sin cabecera SPDX (JSON, Markdown)
LICENSES/        texto de GPL-2.0-or-later
.github/         CI
docs/            SPEC.md, RESEARCH.md
data/            panels.json, unidad systemd, servicio D-Bus, iconos
src/effect/      efecto JS (metadata.json, contents/)
src/daemon/      oledcared
src/ctl/         oledcarectl
src/kcm/         módulo de Preferencias
src/applet/      applet de bandeja
src/sense/       plugin C++ (opción CMake BUILD_SENSE)
src/common/      detección, configuración, modelos
tests/unit/      Qt Test
tests/nested/    pruebas en KWin virtual
packaging/       arch, rpm, deb
spikes/          solo effect-cpp, prueba de concepto del muestreo; se borra al cerrar la fase 5
```

## 10. Riesgos

| Riesgo | Mitigación |
|---|---|
| El *scanout* bloqueado perjudica a juegos (confirmado en el binario, no medido en pantalla) | RF5 y verificación en hardware en la fase 4 |
| Otro efecto de KWin borra `WindowForceBlurRole` y el panel desplazado pierde el desenfoque | El efecto lo repone; `check-plasma-blur.py` lo comprueba tras ocultar el panel y tras cambiar de escritorio |
| Mientras hay un panel desplazado, KWin repinta la pantalla entera en cada fotograma, no solo lo que cambia (leído en la fuente, sin medir) | Medir el consumo en hardware en la fase 4. En reposo no hay fotogramas |
| Sin aceleración gráfica (máquina virtual, driver ausente) KWin no carga el efecto, y no hay ningún aviso: el usuario se cree protegido | El daemon lo detecta (fase 2) y la interfaz lo explica (fase 3) |
| Conflicto con otros efectos que cambian el brillo, como `diminactive` | Detectarlo y avisar en el KCM |
| La API de efectos cambia en Plasma futuras | El núcleo usa solo API scripted; CI contra la versión estable y la de desarrollo |
| Falso positivo al detectar un LCD | Solo se pierde algo de brillo en el panel; se corrige con un clic |
| El usuario cree que elimina el burn-in | Textos honestos (principio 4) |

## 11. Pendiente de decidir

- Nombre público y dominio inverso definitivo para D-Bus; `org.plasmaoledcare` es provisional.
- Si se propone a KDE como parte de Plasma después de la 1.0.
