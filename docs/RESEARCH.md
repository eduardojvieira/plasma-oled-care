# Investigación previa

Fecha: 2026-12-17. Base del [SPEC.md](SPEC.md). Cada afirmación indica de dónde sale: **medido** aquí, **leído** en la fuente, o **sin verificar**.

## 1. Entorno de pruebas

KWin y Plasma 6.8.4, Qt 6.12.1, KDE Frameworks 6.33, Wayland, Arch/CachyOS. GPU Intel Iris Xe + NVIDIA RTX 3080 Ti. Panel interno Samsung `ATNA60YV02-0`, 3840x2400 a escala 1.5.

Las pruebas corren en un KWin virtual aislado (`tests/nested/run-nested.sh`), que usó la GPU NVIDIA. Ninguna se ejecutó en la sesión real. Por tanto, **no se ha medido nada en pantalla física**: ni *direct scanout*, ni consumo, ni aspecto del desenfoque del panel.

## 2. Resultados medidos

| Pregunta | Resultado | Consecuencia |
|---|---|---|
| ¿Puede un efecto JS atenuar el panel de forma persistente? | Sí. Factores 1.0, 0.5 y 0.2 dan 255, 186 y 122 sobre blanco | Opera en luz lineal, proporcional a la emisión |
| ¿Puede desplazarlo sin emborronar? | Sí, a escalas 1, 1.25, 1.5 y 2, si el desplazamiento es entero en píxeles de dispositivo | Dividir por la escala: `Translation` usa píxeles **lógicos** |
| ¿Y si no se divide por la escala? | A escala 2, pedir 1 mueve 2 px; a 1.5, la línea de 1 px se reparte en grises | Ver la corrección de abajo |
| ¿Cuesta fotogramas en reposo? | 0 fotogramas por intervalo de 2 s una vez estable | RN1 es alcanzable |
| ¿Tiene temporizadores el JS? | No: `QTimer`, `Timer`, `setTimeout`, `setInterval` y `callDBus` no existen | Hace falta un daemon |
| ¿Puede un proceso externo dirigirlo en vivo? | Sí, con `kwriteconfig6` + `reconfigureEffect` | Contrato daemon → efecto |
| ¿Funciona `readConfig` sin esquema? | No, devuelve el valor por defecto | `main.xml` obligatorio |
| ¿Bloquea el *direct scanout*? | `Effect::blocksDirectScanout()` devuelve `true` y ni `AnimationEffect` ni `ScriptedEffect` lo redefinen (símbolos y desensamblado de `libkwin`) | RF5: cancelar animaciones |
| ¿Se puede leer la pantalla reducida en C++? | Sí. A 1280x800, 0.3–0.7 ms y 4.4 ms en un caso; a 3840x2400, 0.35–2.8 ms y 7–8 ms en la primera | Lectura asíncrona; repetir en GPU integrada |
| ¿Sirve el daño para detectar zonas estáticas? | No. Un cuadro de 20 px que parpadea marca los 1280x40 del panel | Comparar muestras |
| ¿Funciona el desplazamiento de toda la pantalla? | Sí, con un `RenderViewport` desplazado, pero deja franjas negras en los bordes | Experimental |
| ¿Se puede detectar el OLED de esta máquina? | El conector no expone `panel_type` (driver Intel) y el EDID no declara la tecnología; solo contiene el texto `ATNA60YV02-0` | Detección por capas |
| ¿Funciona el KWin virtual sin GPU? | Sí. Con `/dev/dri` oculto compone con OpenGL ES sobre llvmpipe, pero no carga el efecto JS | Sin aceleración el efecto no actuaría; habrá que detectarlo y explicarlo |
| ¿Y con `KWIN_EFFECTS_FORCE_ANIMATIONS=1`? | Lo carga, y las 28 comprobaciones dan los mismos valores que con la GPU, también con las 5 sesiones de ctest a la vez | Las pruebas anidadas pueden correr en una CI sin GPU |

Otros datos comprobados en el sistema:

- KWin anuncia `ext_idle_notifier_v1` versión 2. La cabecera de `KIdleTime` no tiene opción para ignorar inhibidores.
- El auto-ocultado del panel se lee con `org.kde.PlasmaShell.evaluateScript` (`panel.hiding`). La escritura no se ha probado.
- Los tiempos de PowerDevil están en `~/.config/powerdevilrc`, p. ej. `[AC][Display] TurnOffDisplayIdleTimeoutSec`.
- Las propiedades DRM y el EDID se leen como usuario normal.
- `BackendOutput::deviceOffset` está documentado en su cabecera para las franjas negras al duplicar pantalla, y el protocolo `kde_output_management_v2` (v22) no lo expone.
- `kwin_wayland` se instala con `cap_sys_nice=ep`, así que el kernel oculta su `/proc/PID/environ` incluso a su propio usuario.
- Con GPU, el backend virtual rechaza `KWIN_COMPOSE=Q`: escribe que va a salir, pero el proceso sigue vivo sin registrarse en D-Bus.

### Corrección: la escala de las primeras pruebas

Hasta la fase 1, este documento decía que `Translation` usaba píxeles de dispositivo y que dividir por la escala emborronaba. Era falso. `kwin_wayland --virtual --scale 1.5` solo agranda el modo y deja la salida a escala 1, así que aquellas pruebas "a cuatro escalas" corrieron todas a escala 1. Ahora `run-nested.sh` fija la escala en `kwinoutputconfig.json`, y se niega a seguir si KWin no informa de la escala pedida.

### Medido en la fase 1

| Pregunta | Resultado | Consecuencia |
|---|---|---|
| ¿Llega `effects.mouseChanged` a un efecto scripted? | Sí, en cada movimiento y clic, con posición lógica, posición anterior y botones. Comprobado con `org_kde_kwin_fake_input` | RF1 y RF4 son viables |
| ¿Se repinta solo al llamar a `redirect()` o `cancel()`? | No: 0 fotogramas, y la animación sigue viva hasta que otra cosa repinte. `set()` sí repinta | El efecto llama a `effects.addRepaint()` |
| ¿Se notaría en las pruebas con capturas? | No: cada captura compone la escena y lo oculta | `check-idle.py` cuenta fotogramas sin hacer capturas |
| ¿Cuesta fotogramas el `delay` de una animación? | No, 0 durante la espera | El retardo de 1500 ms no necesita temporizador |
| ¿Cómo se combinan dos animaciones de brillo? | Se multiplican | Un fundido nuevo puede empezar mientras el anterior vuelve a 1.0, sin saltos |
| ¿Termina sola `redirect(id, Effect.Backward)`? | Sí, y desaparece de `activeEffects` | Restaurar no deja animaciones vivas |
| ¿Sirve `duration: 0`? | No aplica nada | Mínimo 1 ms |
| ¿Se recorta un panel desplazado en el límite de su pantalla? | No: 4 px del panel aparecen en la pantalla contigua | El efecto no lo mueve hacia ese lado |
| ¿Dónde queda una ventana a pantalla completa sin foco? | Debajo de los paneles | RF5 mira el orden de apilado |
| ¿Qué tipo tienen los diálogos en Wayland? | `normalWindow`; `dialog` es `false` | Se reconocen con `transientFor()` |
| ¿Cambia `visible` al mostrar el escritorio? | No; cambia `hiddenByShowDesktop` | Se miran las dos |
| ¿Puede un efecto listar las salidas? | No existe `effects.screens` | Se deducen de las ventanas: el escritorio pone una en cada salida |
| ¿Encuentra KWin un efecto recién instalado sin reiniciar? | Sí, con `loadEffect`; en los primeros 20 s tras arrancar usa una lista guardada | Instalar no exige cerrar la sesión |
| ¿Cómo se detecta que falta aceleración? | `isEffectSupported("oledcare")` devuelve `false` con la composición activa | Requisito de la fase 2 |

Las capturas de pantalla incluyen el atenuado y el desplazamiento.

## 3. Qué hace ASUS

**Portátiles (MyASUS)**, según [ASUS](https://www.asus.com/us/content/3-biggest-oled-display-concerns-and-how-asus-resolves-them/) y su [blog](https://www.asus.com/us/blog/3-things-to-know-before-buying-an-oled-laptop/):

- *Pixel Refresh*: salvapantallas que ilumina y oscurece todos los píxeles por igual tras 30 min de inactividad.
- *Pixel Shift*: mueve "ligeramente" el contenido. ASUS no publica distancia ni intervalo. Un [blog externo](https://techonramen.com/asus-oled-care-settings/) afirma que solo mueve el fondo de pantalla.
- Auto-ocultar y hacer transparente la barra de tareas.
- Apagado de pantalla de fábrica: 5 min con corriente y 4 min con batería.
- Ante una retención de imagen, la [FAQ](https://www.asus.com/us/support/faq/1045098/) aconseja apagar la pantalla al menos una hora, mejor un día.

**Monitores ROG**, según [ASUS ROG](https://rog.asus.com/articles/gaming-monitors/how-to-use-asus-oled-care-to-protect-your-rog-oled-monitor): salvapantallas por falta de movimiento, atenuado de logotipos, de barra de tareas y de bordes, atenuado exterior y global, brillo uniforme y *Target mode*. Sin cifras publicadas.

Los valores numéricos del SPEC son, por tanto, decisiones propias y no copias de ASUS.

## 4. Proyectos existentes

| Proyecto | Qué aporta | Qué le falta |
|---|---|---|
| [kwin-effects-oled-paneldim](https://github.com/erik96/kwin-effects-oled-paneldim) (MIT) | Efecto JS que atenúa paneles por monitor y restaura al pasar el ratón; misma técnica que nuestra fase 1 | Desplazamiento, inactividad, detección, interfaz propia |
| [kwin-panel-hdr-oled-saver-effect](https://github.com/deno/kwin-panel-hdr-oled-saver-effect) | Atenúa el panel por inactividad, con HDR | Los paquetes exigen la versión exacta de KWin |
| [kwin-pixelshift](https://github.com/nreymundo/kwin-pixelshift) (GPL-3.0) | Recoloca la ventana activa con márgenes aleatorios | No mueve paneles; depende de atajo o actividad |
| [Ayuz](https://github.com/Traciges/Ayuz) (GPL-3.0) | Panel de control ASUS en Rust: *Target mode* con `diminactive`, auto-ocultado | Solo ASUS; sin efecto propio |
| [gnome-oled-shield](https://github.com/kimasplund/gnome-oled-shield) (GPL-3.0) | Desplazamiento, refresco y atenuado | Solo GNOME |
| [hyproled](https://github.com/mklan/hyproled) (BSD-3) | Apaga 1 de cada 4 píxeles y los rota | Solo Hyprland; visible en texto |
| [oled-protect](https://github.com/ansulev/oled-protect) (MIT) | Desplazamiento con `xrandr` | Solo X11 |
| [oled-guard](https://github.com/betoldster/oled-guard) (MIT) | Pantalla negra por inactividad; funciona en Plasma | Nada más |

Hueco que cubre este proyecto: una solución única para Plasma que detecta el OLED, atenúa, desplaza, vigila la inactividad y se configura desde Preferencias. No se encontró ninguna propuesta de KDE equivalente, aunque la búsqueda no cubrió bien su gestor de errores.

El código de `kwin-effects-oled-paneldim` se leyó antes de la fase 1. Usa la misma técnica, `Brightness` persistente y `mouseChanged`, pero mantiene la animación a 1.0 con el puntero encima y no tiene en cuenta la pantalla completa. No se ha reutilizado su código.

## 5. Burn-in: qué se sabe

- Una [prueba de larga duración](https://www.techspot.com/article/3178-oled-burn-in-test/) sobre un monitor QD-OLED describe un desgaste gradual, con la barra de tareas y el reloj como zonas marcadas. Los autores esperan mejoras con tema oscuro, salvapantallas corto y menos brillo. Leído en resúmenes de búsqueda, no en el artículo completo.
- En ese panel el subpíxel verde se degradó más que el azul y el rojo. No es extrapolable a otros, así que el modelo de desgaste pesa igual los tres canales.
- El desplazamiento suaviza los bordes de la marca pero no evita el desgaste de una barra ancha. Por eso el atenuado es la medida principal y el desplazamiento, el complemento.
- **Sin verificar**: el exponente `γ = 1.5` del modelo de desgaste. No se encontró una fuente con datos para paneles actuales.

## 6. Señales para detectar OLED

- El kernel define la propiedad de conector `panel_type` con valores `unknown`, `OLED` y `LCD` ([drm_mode.h](https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/drm/drm_mode.h)). Los [parches](https://ratatoskr.run/dri-devel/2026/05/17029003/t) que se encontraron la rellenan en amdgpu y, si falta el dato, desde DisplayID. Sin verificar: versión del kernel en que apareció y si otros drivers la ofrecen.
- DisplayID 2.x tiene un campo de tecnología; `edid-decode` reconoce "Organic LED".

## 7. Pendiente de comprobar en hardware real

1. Que cancelar las animaciones recupera el *direct scanout*.
2. Aspecto del desenfoque, la sombra y el panel flotante al desplazar.
3. Coste del muestreo en GPU integrada a 4K.
4. Comportamiento con HDR activo.
5. Funcionamiento del núcleo en Plasma 6.6 y 6.7.
