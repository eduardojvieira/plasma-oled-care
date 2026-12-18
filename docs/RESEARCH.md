# Investigación previa

Fecha: 2026-12-17. Base del [SPEC.md](SPEC.md). Cada afirmación indica de dónde sale: **medido** aquí, **leído** en la fuente, o **sin verificar**.

## 1. Entorno de pruebas

KWin y Plasma 6.8.4, Qt 6.12.1, KDE Frameworks 6.33, Wayland, Arch/CachyOS. GPU Intel Iris Xe + NVIDIA RTX 3080 Ti. Panel interno Samsung `ATNA60YV02-0`, 3840x2400 a escala 1.5.

Las pruebas corren en un KWin virtual aislado (`tests/nested/run-nested.sh`), que usó la GPU NVIDIA. Ninguna se ejecutó en la sesión real. Por tanto, **no se ha medido nada en pantalla física**: ni *direct scanout* ni consumo.

Con `PLASMA=1`, el banco arranca además un `plasmashell` real. Va dentro de `bwrap`, sin el bus del sistema y sin red, y sin `kded6`, `kdeconnectd` ni KSplash: `kded6` toca el hardware y bloqueaba el arranque hasta 30 s, y `kdeconnectd` busca dispositivos en la red local.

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
- El auto-ocultado del panel se lee y se cambia con `org.kde.PlasmaShell.evaluateScript` (`panels()[0].hiding = 'autohide'`). La escritura se ha probado con un `plasmashell` anidado.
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

### Medido con un panel real de Plasma

La fase 1 se dio por cerrada con un panel de mentira, opaco y siempre visible. Con `plasmashell` aparecieron dos fallos.

**El panel oculto seguía en pantalla.** Una animación viva obliga a KWin a seguir dibujando una ventana oculta. El efecto no escuchaba `EffectWindow.windowHiddenChanged`: con `autohide` y `dodgewindows` el panel no desaparecía, y en `dodgewindows` volvía sin atenuar ni desplazar. Escuchar la señal no basta: al soltar las animaciones de golpe, el panel da un destello a brillo completo (de 189 a 239) mientras `slidingpopups` lo desliza hacia fuera, y otro al volver (203). La solución es:

- Al ocultarse, el efecto cambia sus animaciones por otras finitas con los mismos valores. Las cancela cuando `slidingpopups` termina, que es cuando borra `WindowForceBlurRole`; si nadie desliza el panel, acaban solas a los 250 ms.
- Al reaparecer, atenúa sin fundido.

**El panel translúcido perdía el desenfoque.** `BlurEffect::shouldBlur` no desenfoca una ventana trasladada salvo que tenga `WindowForceBlurRole`. Ponerlo una vez tampoco basta, porque otros efectos lo borran al acabar.

| Pregunta | Resultado | Consecuencia |
|---|---|---|
| ¿Quién borra `WindowForceBlurRole`? | `slidingpopups` al acabar de deslizar un panel, y `slide` en todas las ventanas al cambiar de escritorio. Medido: el desenfoque no volvía | El efecto lo repone al recibir `effects.windowDataChanged` |
| ¿Estropea eso la transición al cambiar el esquema de color (`blendchanges`)? | No: con y sin el efecto, la transición se ve igual de desenfocada | Reponerlo en el acto es seguro |
| ¿Qué ocurre con ese dato al descargar el efecto? | Se queda en la ventana: un script no recibe aviso al descargarse. Al cargarlo otra vez, el efecto lo reconoce y lo limpia | Vaciar `Outputs` antes de descargar |
| ¿Es idéntico el panel desplazado? | El panel opaco, sí, flotante y acoplado, a escalas 1 y 1.5. Un píxel de la esquina varía en 1 nivel de una ejecución a otra, también sin desplazar. La sombra es igual, salvo una fila que a 1.5 difiere en hasta 4 niveles | El aspecto queda comprobado; las pruebas admiten 1 nivel |
| ¿Y el desenfoque? | Acompaña al panel. A 1.5, KWin redondea su borde a píxeles lógicos. En el panel acoplado cambia hasta 7 niveles de 255, y hasta 19 en los píxeles pegados al lateral de la pantalla | Diferencias pequeñas; la prueba las admite |
| ¿Desenfoca KWin sin GPU? | No por defecto: con llvmpipe no carga `blur`. Con `loadEffect` sí, y funciona | `check-plasma-blur.py` lo carga, así que corre también en la CI |
| ¿Se atenúa el fondo visto a través del panel? | No. Sobre blanco el panel pasa de 242 a 200; atenuado entero daría 192 | Un panel opaco protege algo más |
| ¿Cuesta fotogramas en reposo con `plasmashell`? | Ninguno frente al control. El reloj repinta una vez por minuto | RN1 se cumple con un panel real |
| ¿Vuelve con el puntero un panel oculto? | Sí. El puntero tiene que insistir 75 ms en el borde. Con `--no-global-shortcuts`, KWin también desactiva los bordes de pantalla y no vuelve nunca | `run-nested.sh` no usa esa opción con `PLASMA=1` |

### Señales de las que depende que una ventana se vea

Revisadas en la fuente de KWin 6.8.4. `isVisible()` depende de si la ventana está minimizada u oculta, del escritorio y de la actividad.

| Cambio | Señal | Estado |
|---|---|---|
| Panel oculto | `windowHiddenChanged` | Faltaba; añadida |
| Cambio de actividad | `effects.currentActivityChanged` | Faltaba; añadida. KWin no pinta las ventanas de otra actividad aunque estén animadas, así que un fundido no terminaría nunca: se cancela |
| Minimizar, escritorio virtual, cierre | Las que ya se escuchaban | Cubierto |
| Mostrar el escritorio | `effects.showingDesktopChanged` solo llega si es animado; si no, siempre llega `windowActivated` | Cubierto |
| Mover una ventana a otra actividad | Ninguna llega a un script | **Límite conocido**: la animación sigue viva, sin verse, hasta el siguiente cambio que escuche el efecto. Leído, no medido |

### Medido en la fase 2

**Inactividad e inhibidores**

| Pregunta | Resultado | Consecuencia |
|---|---|---|
| ¿Respeta `get_idle_notification` todos los inhibidores? | No: solo los de Wayland. Con un PolicyAgent simulado que anunciaba uno de tipo `idle`, la notificación saltó igual | El daemon consulta también `ActiveInhibitions` de PowerDevil |
| ¿Avisa KWin si aparece un inhibidor cuando la notificación ya ha saltado? | No. `IdleDetector::setInhibited(true)` solo para el temporizador (leído en la fuente, y confirmado al quitar el sondeo: la pantalla no vuelve) | El daemon pregunta con una notificación nueva de 0 ms: si nada la inhibe, salta en el acto |
| ¿Avisa una notificación inhibida de que hay actividad? | No: mientras hay un inhibidor, `activity()` no hace nada. Leído | Quien detecta la entrada es siempre `get_input_idle_notification` |
| ¿Qué tipo tiene `ActiveInhibitions`? | `a(ssssu)`: qué, quién, por qué, modo y marcas. Comprobado también en el PowerDevil real, en solo lectura | Se lee el primer campo, que puede ser `sleep:idle` |
| ¿Cuánto tarda en volver la pantalla? | Medianas de 7 intentos en el KWin anidado: 129 ms con el puntero, 133 ms con una tecla, también con `kwinrc` en un disco real (btrfs, NVMe). 100 ms son del fundido | RF4 se cumple, con margen |
| ¿Ve el efecto las teclas? | No. `mouseChanged` también llega con botones y con modificadores como Mayús, pero no con las demás teclas. Leído, y confirmado con `keyboard_key` | Con el teclado restaura el daemon |

**Daemon**

| Pregunta | Resultado | Consecuencia |
|---|---|---|
| ¿Cuántas veces despierta en 10 min? (RN2) | Una por cada paso del desplazamiento: 3 o 4 en 600 s, según cuántos pasos caigan en esos 10 minutos, con 0.00 s de CPU. El hilo de D-Bus de Qt despierta a la vez las mismas veces | RN2 se cumple |
| ¿Y con toda la pantalla atenuada por la guardia? | 124 en 600 s: dos por cada pregunta a KWin, cada 10 s, más los 4 pasos; 0.01 s de CPU | Excepción escrita en RN2. Solo ocurre sin nadie delante y sin inhibidores |
| ¿Se pierde un cambio escrito mientras el efecto no está cargado? | No. `reconfigureEffect` no hace nada entonces, pero el efecto relee `kwinrc` al cargarse. Leído, y comprobado al cargarlo después de un cambio | El daemon no tiene que repetir nada |
| ¿Qué pasa con la conexión Wayland cuando KWin muere? | Se corta, y Qt cerraría el programa. Además, `kwin_wayland_wrapper` mantiene abierto el socket: se puede conectar, pero nadie contesta hasta que KWin arranca | Conexión propia que nunca espera una respuesta: la espera lo dejaría bloqueado hasta entonces |
| ¿Puede bloquearse `wl_display_dispatch` con el socket listo para leer? | Sí, si solo hay eventos de un objeto que el cliente acaba de destruir: los descarta y espera otro. Con el puntero en marcha al acabar la guardia, el daemon dejó de responder hasta 32 s | Se lee con `wl_display_prepare_read` y `wl_display_read_events`, que no esperan |
| ¿Cuenta un `QTimer` el tiempo suspendido? | No: usa el reloj monótono, que el kernel detiene. Con ese reloj a la décima parte, una pausa de 5 s duraba 52 s | `timerfd` con el reloj de pared para la pausa y los tics. Simulado, sin suspender la máquina |
| ¿Llega `mouseChanged` sin que nadie toque el ratón? | Sí: al desaparecer el monitor del puntero, KWin lo lleva a otro (`updateAfterScreenChange`). La posición anterior queda entonces fuera de toda pantalla | El efecto no lo toma por entrada del usuario |
| ¿Llega siempre el aviso de `kwriteconfig6 --notify`? | No: en 4500 cambios faltaron 3 señales en el bus, sin el daemon en marcha. Parece que el programa termina antes de enviarla (inferido) | Las pruebas emiten la señal ellas mismas. Un KCM no termina al guardar |
| ¿Funciona con las restricciones de la unidad? | Sí: el daemon y `oledcarectl reset` corren con el mismo filtro de llamadas al sistema, solo sockets `AF_UNIX` y sin memoria ejecutable. Primero emulado con `libseccomp`; después, con un `systemd --user` privado (fila siguiente) | La unidad no usa *namespaces*, que algunas distribuciones no permiten |
| ¿Ejecuta systemd el `ExecStopPost` y relanza el daemon? | Sí. Con un `systemd --user` 262 privado, en una caja aislada y con las restricciones de la unidad: tras `SIGKILL` ejecuta `ExecStopPost` y relanza el daemon, también en plena guardia. Tras varias muertes seguidas, la unidad queda en `failed` con la pantalla normal, y vuelve al reiniciar `graphical-session.target` | RN4 se cumple. Falta verlo en una sesión real: los pasos están en el SPEC, fase 2 |

**Detección**

Se contrastó con los 143 283 EDID digitales de [linuxhw/EDID](https://github.com/linuxhw/EDID):

- 201 declaran OLED y 188 LCD en el bloque *Display Parameters* (0x21) de DisplayID 2.x, byte 27, bits 4 a 6. Ninguno usa el bloque equivalente de DisplayID 1.x, así que no se lee.
- Casi todos los que lo declaran son paneles de portátil. Ningún monitor OLED con "OLED" en el nombre lo declara, ni tampoco 85 de los 107 paneles `ATNA*` de Samsung: la base de modelos es imprescindible.
- LG usa `LG TV SSCR2` en televisores OLED y LCD, por lo que no está en la base.
- El panel de la máquina de desarrollo se detecta como "probable" leyendo su `/sys` real.

**Sin comprobar**: la lectura de `panel_type`. Ningún conector de la máquina de desarrollo tiene esa propiedad; el nombre y los valores salen de la fuente del kernel.

### Medido en la fase 3: auditoría (RF6)

Fuentes leídas: powerdevil y plasma-workspace 6.8.4. PowerDevil no corre en la caja, porque necesita el bus del sistema: las pruebas usan uno simulado (`fakepowerdevil.py`, `fakebrightness.py`).

| Pregunta | Resultado | Consecuencia |
|---|---|---|
| ¿Relee PowerDevil `powerdevilrc` cuando cambia? | No lo vigila. `refreshStatus()` llama a `reparseConfiguration()` y después a `loadProfile(true)`, que es donde `DPMS::loadAction` toma el tiempo de apagado. `reparseConfiguration()` solo recarga los ajustes globales. Leído | El daemon escribe el archivo y llama a `refreshStatus`. El PowerDevil simulado anota la llamada con el archivo tal como estaba: ya tenía el valor nuevo |
| ¿Qué significa "nunca" en `powerdevilrc`? | `TurnOffDisplayWhenIdle=false` o un tiempo negativo. El mínimo efectivo es 30 s. Sin clave: 600, 300 y 120 s en `AC`, `Battery` y `LowBattery`; en modo tableta, 600, 120 y 60. Leído | El daemon usa los de escritorio |
| ¿Dice el script de Plasma el modo de un panel? | No siempre: `panel.hiding` devuelve `none` también para `windowsgobelow`, porque a `Panel::hiding()` le falta ese caso. Medido con `plasmashell` en la caja | El daemon lo distingue con `panelVisibility=3` de `[PlasmaViews][Panel N]`. Desde el script, `ConfigFile('plasmashellrc')` lee la misma copia en memoria que usa `plasmashell`, así que el valor está al día |
| ¿Funciona `plasma-apply-colorscheme` sin memoria escribible y ejecutable? | Sí. Se probó con el daemon bajo `PR_SET_MDWE`, que heredan sus hijos. Control: con esa restricción, un `mmap` escribible y ejecutable falla; sin ella, funciona | `dark-theme` se aplica desde el daemon. Es una `QGuiApplication` que no muestra nada: el daemon la lanza con `QT_QPA_PLATFORM=offscreen` y no depende de KWin |
| ¿Avisa `org.kde.ScreenBrightness` de los cambios? | Sí. PowerDevil emite `PropertiesChanged` en el objeto de cada pantalla, con `Brightness`, y también con `MaxBrightness` si cambia el rango. Leído | El daemon pregunta una vez al aparecer el servicio y luego solo escucha. La prueba comprueba que no vuelve a preguntar |
| ¿Funciona `org_kde_kwin_dpms` en el KWin anidado? | Sí. `set(off)` apaga la salida virtual y KWin envía `mode`. Al mover el puntero con `fake_input`, se enciende. Medido | "Apagar pantalla ahora" se prueba de verdad, y `panel-rest` sigue esos avisos |
| ¿Despierta más el daemon por la auditoría? | No. En 600 s con intervalo de 180 s: 4 despertares del hilo principal y 4 del de D-Bus, con y sin un servicio de brillo seguido tras un `Audit()`. 0 despertares en 10 s después de `Audit()` | RN2 se mantiene. `check-daemon-wakeups.py` mide ya con la auditoría y el brillo activos: la medida larga sale de ahí |
| ¿Cómo se prueba un día entero, o una suspensión? | Con `fixtures/movedclock.c` (`LD_PRELOAD`), que adelanta los relojes del daemon: el tiempo despierto mueve todos, y el suspendido solo el de pared y `CLOCK_BOOTTIME` | Medias de brillo de 24 h, 8 h sin descanso, suspensiones cortas y largas, y 11 min con el daemon parado, en segundos |

**Suspensión.** El tiempo encendida se mide con `CLOCK_MONOTONIC`, que se detiene al suspender, y el descanso con `CLOCK_BOOTTIME`, que no. Si KWin avisa de que apaga la pantalla al suspender, el descanso se cuenta como pantalla apagada; si no avisa, como suspensión. El resultado es el mismo: 10 min o más son un descanso. Comprobado solo con los relojes desplazados, no con una suspensión real.

**Sin comprobar**:

- Que el PowerDevil real aplique el tiempo nuevo tras `refreshStatus`.
- Si KWin manda `mode` de apagado al suspender.
- Si un panel ejecuta su compensación durante una suspensión, cuando puede estar sin corriente. La auditoría lo cuenta como descanso.
- El brillo de una pantalla real: `display0` es la primera que conoce PowerDevil. Con un monitor externo por DDC/CI puede no ser el panel OLED.

### Medido en la fase 3: interfaz, atajo, notificación e instalación

Todo en el KWin anidado de 6.8.4 y, para el applet y las teclas, con un `plasmashell` real en la caja (`PLASMA=1`).

| Pregunta | Resultado | Consecuencia |
|---|---|---|
| ¿Funciona `KGlobalAccel` en el daemon (D9)? | No: crear una `QAction` en un `QCoreApplication` cuelga el proceso. kglobalacceld vive dentro de `kwin_wayland`, y `org.kde.kglobalaccel` existe también con `--no-global-shortcuts`, aunque así KWin no atiende las teclas. | El daemon habla con kglobalaccel por D-Bus: `doRegister` y `setShortcut(as, ai, u)` con `SetPresent` (2) y sin `NoAutoloading`, para conservar la tecla del usuario. Escucha `globalShortcutPressed`. `shortcut(as)` solo responde con el identificador completo de cuatro textos: con dos devuelve una lista vacía. |
| ¿Funciona `KNotification`? | Sí, en un `QCoreApplication`, si encuentra el notifyrc: el daemon lo lleva dentro, en `:/knotifications6/`, y además lo instala. Los botones solo funcionan mientras vive el objeto: la notificación es persistente. | Sin cambiar D9. |
| ¿Qué pasa si el daemon pregunta antes de que Plasma arranque? | El archivo de activación de Plasma lanza `plasma_waitforname`, que retiene la llamada hasta 60 s, pero una llamada D-Bus solo espera 25 s: la pregunta se perdería. | El daemon espera a que aparezca `org.freedesktop.Notifications`. La prueba espera 27 s antes de dar el servidor. |
| ¿Qué ofrece `org.kde.plasma.workspace.dbus` a un applet QML? | `DBusServiceWatcher` (6.1), `asyncCall` (6.2), `Properties` y `SignalWatcher` (6.4) y un arreglo de registro (6.5). Envuelve los valores: un texto llega como objeto y una lista de textos no es un `Array`. `DBus.Properties` no decodifica `PropertiesChanged`. En `asyncCall` la clave es `iface` y la firma va entre paréntesis. | El applet usa `GetAll` y un `SignalWatcher` sobre `org.freedesktop.DBus.Properties`. Mínimo: Plasma 6.5. |
| ¿Aparece el applet solo en la bandeja? | Sí, sin añadirlo a mano: con `X-Plasma-NotificationAreaCategory` y `EnabledByDefault`. Copiado con Plasma en marcha, como hace `cmake --install`, aparece al siguiente inicio de sesión. Con `kpackagetool6`, al momento, si Plasma lleva más de 20 s en marcha: antes, KPackage responde con la lista que leyó al arrancar. | `check-plasma-tray.py`. |
| ¿Encuentra Preferencias del sistema un módulo en `~/.local`? | No: solo busca en las rutas de plugins de Qt. Un `.desktop` en `plasma/systemsettings/externalmodules/` lo lista y lo abre con `kcmshell6`, pero KService solo lanza un `.desktop` fuera de los sitios de siempre si es ejecutable; si no, muestra un aviso. | Componente `externalmodule`, que se instala ejecutable. Formas de instalarlo, abajo. |
| ¿Toman los programas de la caja el tema de KDE? | Solo con `XDG_CURRENT_DESKTOP=KDE`, `KDE_FULL_SESSION=true` y `KDE_SESSION_VERSION=6`; sin ellos Qt no carga el tema de plataforma de KDE y pierde colores, fuentes y estilo. | `ui.DESKTOP`. |
| ¿Se puede usar la interfaz con el teclado y leerla con un lector de pantalla? | Se comprobó por AT-SPI: Tab llega a todos los controles del KCM, de la auditoría y del applet, cada uno con nombre, y sus acciones llegan al daemon. Hallados y corregidos: el botón del atajo se leía «None» y el applet no seguía los cambios del daemon. | `check-ui-keyboard.py`, `check-plasma-applet.py`. Sin probar con orca, que no está instalado. |

**Arranque del daemon con un systemd real.** ¿Arranca el KCM el daemon con un systemd real? Sí. Se comprobó con un `systemd --user` 262 privado, dentro de bwrap y sin acceso a `/run/user/1000`, al bus del sistema ni al journal. Sus unidades, su configuración y su `XDG_RUNTIME_DIR` estaban en la caja, su API en el bus de la caja y tenía un cgroup propio, borrado al acabar. Con la unidad instalada, con sus restricciones, y el daemon en el KWin anidado, el `ServiceControl` real pasó por estos estados. «Iniciar» desde `inactive` da `starting` y luego `active`, y deja el enlace en `graphical-session.target.wants`, como `systemctl --user enable`. Tras un `SIGKILL` muestra `inactive` unos 20 ms, luego `starting` y `active`: systemd lo relanza solo. Tras cinco muertes seguidas queda en `start-limit-hit`. «Reintentar» desde `start-limit-hit` y desde `failed` lo devuelve a `active`, con un `inactive` de unos 3 ms entre los dos `starting`, menos de un fotograma. La unidad instalada solo se queda en `failed` por el límite de arranques: para ver `failed` sin más hubo que añadir `Restart=no` en la caja. El ensayo encontró dos fallos, ya corregidos: el KCM leía todos los estados como `inactive` y «Reintentar» no llamaba a `ResetFailedUnit`.

**Formas de que Preferencias del sistema encuentre el módulo**, ensayadas en la caja con un prefijo de usuario:

| Forma | Qué hace falta | Coste |
|---|---|---|
| A. `QT_PLUGIN_PATH` | Añadir `<prefijo>/lib/plugins` (con el prefijo `~/.local`, ECM instala ahí los plugins, no en `lib/qt6/plugins`) en `~/.config/environment.d/` | Volver a iniciar sesión. Afecta a todos los programas Qt de la sesión. Queda dentro de Preferencias del sistema, como cualquier módulo. |
| B. Módulo externo | `cmake --install <build> --prefix <prefijo> --component externalmodule` | Nada más. Se lista en Pantalla y se abre en una ventana propia; Preferencias del sistema muestra además una página que avisa de que lanzó otro programa. El lanzador de aplicaciones (`krunner_systemsettings`) no lee `externalmodules/`: por eso el componente instala también `applications/org.plasmaoledcare.kcm.desktop`, que `krunner_services` sí encuentra. Comprobado escribiendo «oled» en Kickoff, leído por AT-SPI. |
| C. Sin integrar | `kcmshell6 <prefijo>/lib/plugins/plasma/kcms/systemsettings/kcm_oledcare.so` | Nada. No aparece en Preferencias del sistema; se abre desde un lanzador o la terminal. |
| D. Instalación del sistema | Prefijo `/usr` con `sudo`, o un paquete (fase 4) | Permisos de administrador. Es la forma normal; no se pudo ensayar sin root. |

**Sin comprobar**:

- La lectura con orca: pasos para hacerlo a mano en el informe de la fase.
- Una tecla real del atajo en una sesión real: en la caja se pulsó con `fake_input` en un KWin sin `--no-global-shortcuts`.
- La notificación en el Plasma real: en la caja la recibe un servidor de notificaciones simulado.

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
- DisplayID 2.x tiene un campo de tecnología; `edid-decode` reconoce "Organic LED". Su posición está comprobada en la sección 2.

## 7. Pendiente de comprobar en hardware real

1. Que cancelar las animaciones recupera el *direct scanout*.
2. Consumo con un panel desplazado: KWin usa entonces el camino de pintado genérico y repinta la pantalla entera en cada fotograma. Leído en la fuente, no medido.
3. Coste del muestreo en GPU integrada a 4K.
4. Comportamiento con HDR activo.
5. Funcionamiento del núcleo en Plasma 6.6 y 6.7.
6. `panel_type` en un equipo con amdgpu y un kernel que lo ofrezca.
7. Que una pausa con hora termina a tiempo tras una suspensión real.
8. Que tocar una pantalla táctil termina la guardia. KWin lo cuenta como actividad (leído); el banco no simula toques.
9. Auditoría: que PowerDevil aplique el apagado tras `refreshStatus`, el brillo de `display0` en un equipo con varias pantallas, y `panel-rest` con una suspensión real.
