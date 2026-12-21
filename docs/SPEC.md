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
| D9 | El daemon es un `QCoreApplication` con **conexión Wayland propia**, no un `QGuiApplication` | Qt termina el programa cuando KWin se reinicia. Con conexión propia, el daemon sobrevive, reconecta y conserva la pausa |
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

**`oledcared`**: servicio de usuario systemd, sin ventanas. Decide la política: qué salidas son OLED, en qué etapa de inactividad está la sesión y cuándo avanza el desplazamiento. Solo lo arranca systemd, con la sesión gráfica: no tiene activación por D-Bus.

**Efecto `oledcare`**: solo ejecuta. Recibe parámetros ya resueltos y reacciona a lo que exige respuesta inmediata: ratón sobre el panel, foco y pantalla completa.

**`kcm_oledcare`**: módulo QML (Kirigami) en Preferencias del sistema, sección Pantalla. Preferencias del sistema solo busca módulos en las rutas de plugins de Qt: instalado en un prefijo de usuario como `~/.local`, el componente `externalmodule` lo lista igualmente y lo abre en una ventana propia (RESEARCH.md, fase 3). El lanzador de aplicaciones tampoco lee módulos fuera de esas rutas, así que ese componente deja además una entrada visible y buscable, `org.plasmaoledcare.kcm.desktop`, que abre el módulo con `kcmshell6`. Con el plugin en una ruta de Qt, como lo deja un paquete, el lanzador lo encuentra sin esa entrada.

La interfaz se explica sola. No usa los nombres internos de este documento: «paneles» son «la barra de tareas y otras barras», la guardia estática es «cuando nadie usa el equipo» y los fundidos, «un cambio de brillo dura». Cada sección lleva debajo una frase llana que dice qué hace y para qué, y esa frase es también la descripción accesible del primer control de la sección, que es lo que un lector de pantalla dice al llegar. No hay botón «Ayuda»: no existe manual que abrir.

**Applet**: estado, pausa temporal y acceso a la configuración. Solo QML: habla con el daemon mediante `org.kde.plasma.workspace.dbus`, que no es API estable. Usa `DBusServiceWatcher` (Plasma 6.1), `asyncCall` (6.2) y `SignalWatcher` (6.4), y depende de un arreglo de registro de 6.5: necesita Plasma 6.5 o posterior; solo se ha probado en 6.8.4. Con un Plasma anterior, la bandeja muestra el error de carga de Plasma en lugar del applet; el KCM y la CLI siguen funcionando.

**`oledcarectl`**: las mismas operaciones por terminal. Es también la vía de prueba automática.

**`oledcare_sense`**: paquete aparte, ligado a la versión de KWin.

### Contrato daemon → efecto

- El efecto JS **no tiene temporizadores ni D-Bus**. Todo ritmo externo le llega con `org.kde.kwin.Effects.reconfigureEffect("oledcare")`, que emite `effect.configChanged`.
- El daemon es el único que escribe `kwinrc [Effect-oledcare]`. La política del usuario vive en `plasmaoledcarerc`.
- El efecto lee `kwinrc` al cargarse y con cada `reconfigureEffect`. Si no está cargado, la llamada no hace nada.
- Los tics no escriben en disco. El daemon nunca espera respuesta: lo despertaría otra vez.
- El paso del desplazamiento se calcula en el efecto con `Date.now()` e intervalo, así un tic no escribe en disco.
- El esquema `contents/config/main.xml` es obligatorio. Sin él, `readConfig` devuelve siempre el valor por defecto.
- Antes de descargar el efecto hay que ejecutar `oledcarectl reset`, que vacía el grupo y llama a `reconfigureEffect`. Un efecto scripted no puede limpiar al salir: si se descarga con el panel desplazado, deja puesto `WindowForceBlurRole`. No se nota, y desaparece al volver a cargarlo, al ocultarse el panel o al cambiar de escritorio.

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
| `GuardPanelDim`, `GuardScreenDim` | Double | 0.2, 0.7 | Factores de la guardia estática (RF4). El daemon escribe 1.0 en `GuardScreenDim` mientras no le conste que no hay inhibidores |

El esquema del efecto solo declara las claves que ya lee. `FadeMs` es literal: no lo escala la velocidad de animación de Plasma, porque el daemon ya entrega parámetros resueltos.

**Claves escritas a mano.** Quien probó el efecto antes del daemon puede tener claves suyas en `[Effect-oledcare]`. La primera vez que arranca, el daemon las importa a `plasmaoledcarerc`:

- Los valores pasan a ser la política del usuario, recortados a sus límites.
- Cada conector de `Outputs` se convierte en la elección "es OLED" para el monitor que haya conectado ahí en ese momento.
- `ShiftStepOverride` y `Stage` se descartan: la primera es para pruebas y detendría el desplazamiento para siempre.

Solo ocurre una vez (`EffectKeysImported`). Desde entonces el grupo es del daemon, y lo que se escriba a mano en `kwinrc` se pierde: los cambios van en `plasmaoledcarerc`. `reset` también las importa antes de borrar el grupo, para no perderlas.

### Política del usuario: `plasmaoledcarerc`

| Grupo | Claves |
|---|---|
| `[General]` | `Enabled`, `EffectKeysImported` |
| `[Guard]` | `GuardEnabled` (sí), `GuardTimeoutSec` (300) |
| `[Effect]` | Las del efecto que elige el usuario, con los mismos nombres y valores por defecto |
| `[Displays][<identidad>]` | `Type` (`oled` o `lcd`) y `Label`, solo para que una persona la reconozca |

El daemon aplica los cambios al momento si quien escribe avisa, como hacen los KCM o `kwriteconfig6 --notify`. Este último pierde el aviso muy de vez en cuando (RESEARCH.md): si un cambio no se aplica, basta con repetirlo con otro valor o reiniciar el daemon.

### API D-Bus

Servicio `org.plasmaoledcare.Daemon`, objeto `/Daemon`, interfaz `org.plasmaoledcare.Daemon1`.

| Miembro | Firma | Uso |
|---|---|---|
| `Stage`, `Enabled` | propiedades `i`, `b` | Estado. `Stage`, como en el contrato con el efecto |
| `PausedUntil` | propiedad `x` | Segundos desde 1970; 0 sin pausa, -1 hasta reanudar |
| `Outputs` | propiedad `aa{sv}` | `uuid`, `connector`, `label`, `type`, `source`, `confirmed`, y `autoType` y `autoSource`: lo que serían `type` y `source` sin la elección del usuario |
| `EffectState` | propiedad `s` | `loaded`, `not-loaded`, `not-installed`, `unsupported` (KWin compone sin aceleración gráfica) o `unknown` (KWin no responde). Al leerla se vuelve a preguntar a KWin |
| `SenseAvailable` | propiedad `b` | Plugin cargado y compatible |
| `OtherDimmingEffects` | propiedad `as` | Otros efectos de KWin cargados que también cambian el brillo: `diminactive`. No cuenta `dimscreen`, que viene cargado por defecto y solo actúa detrás de los diálogos de contraseña. Al leerla se vuelve a preguntar a KWin |
| `Pause(u segundos)`, `Resume()` | métodos | 0 segundos = hasta reanudar |
| `SetOutputType(s uuid, s tipo)` | método | `oled`, `lcd` o `auto` |
| `EnableEffect()` | método | Escribe `[Plugins] oledcareEnabled=true` en `kwinrc` con aviso (`KConfig::Notify`), como Efectos de escritorio. KWin lo carga al momento y en cada inicio de sesión, aunque el usuario lo hubiera desactivado allí |
| `Preview(a{sv})`, `StopPreview()` | métodos | Muestra `PanelDim`, `TargetDim`, `GuardPanelDim` o `GuardScreenDim` (de 0 a 1) en lugar de los guardados; si hay uno de la guardia, con la guardia. Dura hasta `StopPreview()`, hasta que quien llamó deja el bus o hasta 15 s después de la última llamada. El KCM la renueva cada 5 s, así que también acaba si se cuelga |
| `Audit()` → `aa{sv}` | método | Auditoría de ajustes (RF6). No cambia nada. Una entrada por comprobación y objetivo: `id`, `check`, `target`, `ok` y `current`. Las que se pueden deshacer llevan además `undoable` y `undoBlocked`, y `previous` si hay un arreglo guardado. Según la comprobación, también `proposed`; `currentName`, `proposedName` y `previousName` (`dark-theme`); `since`, `complete` y `available` (`brightness`); `everyScreen` (`panel-rest`). `brightness` y `panel-rest` solo aparecen con una salida OLED conectada. Detalle en el XML |
| `ApplyFix(s id, s opción)`, `UndoFix(s id)` | métodos | Aplica el arreglo de una entrada que no está bien y contesta al terminar. La opción es `autohide` o `dodgewindows` en `panel-autohide`, y vacía en las demás. `UndoFix` devuelve exactamente lo que había, también tras reiniciar el daemon, y falla si alguien lo cambió después |
| `Reset()` | método | Devuelve la pantalla a su estado normal: borra el grupo del efecto y queda en pausa hasta `Resume()`. Da error si no puede escribir `kwinrc` |

Los cambios se anuncian con `PropertiesChanged`. KWin no avisa cuando un efecto se carga o se descarga: el daemon mira `EffectState` al arrancar, al volver KWin, en cada tic mientras no funcione, y al leer la propiedad.

### `oledcarectl`

| Orden | Qué hace |
|---|---|
| `status` | Protección, estado del efecto y pantallas. Sale con 0 solo si el daemon está en marcha y el efecto, cargado |
| `set-type <conector> <oled\|lcd\|auto>` | Elige el tipo de una pantalla. Admite también su identidad |
| `pause [90s\|15m\|1h]`, `resume` | Pausa y reanudación |
| `reset` | Como `Reset()`. Si el daemon no está o no responde, lo hace por su cuenta: es lo que ejecuta `ExecStopPost` |
| `audit` | La auditoría (RF6): cada entrada con su valor, el propuesto y la orden que lo aplica o lo deshace. Sale con 0 aunque haya recomendaciones |
| `fix <id> [opción]`, `undo <id>` | Como `ApplyFix` y `UndoFix` |

Sale con 1 si algo falla y con 2 si no entiende la orden. Nunca arranca el daemon.

## 5. Detección de OLED

Se evalúa en orden y gana la primera respuesta. El resultado se guarda por identidad del monitor (hash del EDID), no por conector, porque los conectores se renumeran.

1. **Elección del usuario.**
2. **Propiedad DRM `panel_type`** del conector: `OLED` o `LCD`. `unknown` o ausente pasa a la siguiente capa.
3. **DisplayID 2.x** dentro del EDID: campo de tecnología del dispositivo.
4. **Base de modelos** `data/panels.json`, ampliable por la comunidad. Compara el nombre y los textos del EDID con patrones. Ejemplo: el descriptor `ATNA*` de los paneles OLED de portátil de Samsung. Resultado: "probable".
5. **Desconocido.**

Comportamiento:

- Capas 1 a 3: se protege directamente.
- Capa 4: se protege y se pregunta con una notificación: «Parece que esta pantalla es OLED, así que se está protegiendo. ¿Es correcto?», con «Sí, es OLED» y «No, no lo es». La respuesta queda como elección del usuario. Se pregunta una sola vez por monitor, conteste o no, también tras reiniciar el daemon (`[AskedType]` de `oledcaredstaterc`). Si aún no hay servidor de notificaciones, porque Plasma tarda en arrancar, espera a que aparezca.
- Quien acaba de instalar el programa tiene que enterarse de que hay interfaz. La pregunta lleva un tercer botón, «Configurar…», que abre el módulo. Si no hay nada que preguntar, el daemon muestra una sola vez (`[General] Welcomed` de `oledcaredstaterc`) una notificación que dice si hay una pantalla OLED protegida o ninguna, con ese mismo botón. El módulo se abre con `systemd-run --user`, fuera de la unidad del daemon: dentro heredaría `MemoryDenyWriteExecute`, que impide a QML compilar, y se cerraría al parar el daemon. La unidad instalada le dice cuál es el plugin (`OLEDCARE_KCM`).
- Capa 5: no se protege. El KCM muestra "Tipo desconocido" con un selector.
- Conectar o desconectar monitores reevalúa las salidas sin reiniciar nada.
- Se lee de `/sys/class/drm/*/edid` y de libdrm como usuario normal. Nunca se pide root.
- Sin EDID, la identidad es el conector (`connector:DP-1`): no hay nada mejor.
- Con dos GPU puede haber dos conectores con el mismo nombre: cuenta el que tiene un monitor.
- El EDID lo escribe el monitor, así que se trata como dato no fiable: de un bloque base corrupto no se lee nada (su identidad sigue siendo el hash), y una extensión corrupta se ignora.
- Dos monitores iguales cuyo EDID no lleva número de serie comparten identidad: `set-type` cambia los dos.
- Al abrir `/dev/dri/cardN`, el daemon renuncia en el acto a ser *master*. Si lo conservara mientras el usuario está en otra terminal virtual, KWin no podría recuperar la pantalla.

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
- Usa `ext_idle_notifier_v1` versión 2. `get_input_idle_notification` ignora los inhibidores y `get_idle_notification` los respeta. `KIdleTime` no ofrece esa opción.
- Tras 5 min sin entrada: los paneles bajan a `0.2`, aunque haya inhibidores.
- Si además no hay inhibidores activos, toda la pantalla baja a `0.7`.
- **Los inhibidores vienen de dos sitios que no se conocen entre sí**, y cuenta cualquiera de los dos:
  - Los de Wayland, que solo conoce KWin. Únicamente valen los de ventanas visibles.
  - Los de D-Bus, que solo conoce PowerDevil: `ActiveInhibitions` de `org.kde.Solid.PowerManagement.PolicyAgent`. Cuentan los de tipo `idle`, no los que solo impiden la suspensión (`sleep`). `RequestedInhibitions` no sirve: incluye los que el usuario ha bloqueado.
- Si aparece un inhibidor durante la guardia, la pantalla recupera el brillo y los paneles siguen atenuados. Con uno de D-Bus es inmediato. Con uno de Wayland tarda hasta 11 s: una notificación que ya ha saltado no avisa, así que el daemon pregunta con otra nueva cada 10 s mientras toda la pantalla está atenuada.
- Si desaparece el último, toda la pantalla baja 30 s después (o tras el tiempo de la guardia, si es menor). Sin esa espera, la pantalla se atenuaría entre dos vídeos de una lista.
- "Toda la pantalla" es todo lo que se ve en la salida: ventanas, escritorio, menús y notificaciones. Los paneles bajan aunque el puntero esté encima. Lo que aparece durante la guardia sale ya atenuado.
- Cualquier entrada restaura en menos de 200 ms. El efecto restaura por sí mismo al recibir `mouseChanged`, sin esperar al daemon. No ve el teclado ni la pantalla táctil: ahí restaura el daemon.
- Para cumplir esos 200 ms, los fundidos de la guardia duran 100 ms como mucho, aunque `FadeMs` sea mayor.
- Si se desconecta el monitor donde estaba el puntero, KWin lo lleva a otro. No es entrada del usuario: la guardia sigue.
- El efecto solo entra en guardia cuando ve a `Stage` **pasar** a 1. Si la encuentra ya en 1, porque la acaba de terminar el puntero o porque se acaba de cargar, no atenúa.
- RF5 manda: en una salida con una ventana a pantalla completa visible, la guardia no actúa.

### RF5. Pantalla completa

- Con una ventana a pantalla completa visible, el efecto **cancela** todas sus animaciones en esa salida; no basta con poner el factor a 1.0.
- Vale para todo lo que hace el efecto, también para la guardia estática (RF4).
- "Visible" significa por encima de los paneles y no tapada del todo por otras ventanas. Si pierde el foco, KWin la coloca debajo: el panel vuelve a verse y recupera su protección. Tampoco cuenta minimizada, en otro escritorio virtual o al mostrar el escritorio. Para saber si está tapada cuenta lo que ocupan las ventanas, no su transparencia.
- Motivo: un efecto scripted con animaciones vivas bloquea el *direct scanout*, lo que perjudica latencia y consumo.
- Si hay otra salida OLED con panel visible, se mantiene su protección salvo que el usuario active "Priorizar rendimiento en juegos" (`PrioritizeFullScreen`): entonces una ventana a pantalla completa en cualquier salida cancela todo.

### RF6. Auditoría de ajustes

Lista recomendaciones con su estado y un botón por arreglo. **Nunca cambia nada sin pulsarlo**: `Audit()` solo lee, y cada arreglo muestra el valor actual y el que pondrá.

| ID | Comprobación | Arreglo |
|---|---|---|
| `screen-off/<perfil>` | Apagado de pantalla desactivado o mayor de 10 min, en `[<perfil>][Display]` de `powerdevilrc`. Perfil `AC`; `Battery` y `LowBattery`, solo si el equipo tiene batería | 5 min |
| `panel-autohide/<panel>` | Panel siempre visible (`none` o `windowsgobelow`) en una salida OLED | Auto-ocultar o esquivar ventanas |
| `dark-theme` | Esquema de color claro | Esquema oscuro equivalente |
| `brightness` | Brillo medio del último día mayor del 80 % | Solo consejo |
| `panel-rest` | Más de 8 h con una salida OLED encendida sin 10 min apagada | Botón "Apagar la pantalla"; con más pantallas, "Apagar todas las pantallas" |

`panel-rest` explica que muchos paneles ejecutan su compensación con la pantalla apagada. No afirma que nuestro software la ejecute.

**Deshacer.** `ApplyFix` guarda lo que había, también las claves que faltaban, en el estado del daemon (`$XDG_STATE_HOME/oledcaredstaterc`), así que se puede deshacer tras reiniciarlo. Lo guarda **antes** de cambiar nada: si no se puede escribir, el arreglo no se aplica y `ApplyFix` devuelve el error. El del panel es la excepción, porque `plasmashell` solo dice el modo anterior al cambiarlo: ahí el daemon cambia, anota y, si no puede anotar, devuelve el panel a como estaba. Si un arreglo falla después de anotar, la anotación vuelve a ser la anterior. `UndoFix` solo actúa si nadie ha cambiado el valor desde el arreglo; si no, lo deja y la entrada lo indica (`undoBlocked`). `brightness` y `panel-rest` no tienen nada que deshacer. Un arreglo de una entrada que ya está bien se rechaza, salvo el de `panel-rest`: apagar la pantalla siempre se puede. También el de un panel que no está en una salida OLED, que no tiene entrada.

**Cómo se comprueba cada una**

- `screen-off`: "Nunca" es `TurnOffDisplayWhenIdle=false` o un tiempo negativo, y PowerDevil no baja de 30 s. Sin las claves valen los valores por defecto de PowerDevil 6.8 en un escritorio: 10, 5 y 2 min; en modo tableta usa otros, que no se tienen en cuenta. La batería se busca en `/sys/class/power_supply`, solo para leer: la de un ratón (`scope=Device`) no cuenta. PowerDevil no vigila el archivo: tras escribirlo, el daemon llama a `refreshStatus`, que recarga el perfil; `reparseConfiguration` no basta.
- `panel-autohide`: con `evaluateScript` de `plasmashell`, para los paneles cuya pantalla (`screenForConnector`) es una salida OLED. El script de Plasma 6.8 dice `none` también para `windowsgobelow`: el daemon lee el modo que `plasmashell` guarda en `plasmashellrc`, de modo que deshacer devuelve `windowsgobelow` y no `none`. Sin `plasmashell` no hay entradas de paneles.
- `dark-theme`: un esquema es claro si la luminancia relativa de su fondo de ventana (`[Colors:Window] BackgroundNormal`) es 0.18 o más, es decir, L\* 50. Nunca por el nombre: un esquema negro llamado "Light" es oscuro. Se propone el esquema oscuro cuyo identificador comparte el prefijo más largo con el actual; sin ninguno, Breeze oscuro. Se aplica con `plasma-apply-colorscheme`, y deshacer vuelve al anterior por su nombre. Ese programa hereda las restricciones de la unidad, `MemoryDenyWriteExecute` incluida, y funciona con ellas. Si no termina en 20 s, el daemon lo mata y `ApplyFix` devuelve un error: quien llama por D-Bus espera 25 s.
- `brightness`: `Brightness` y `MaxBrightness` de `org.kde.ScreenBrightness`. Sus pantallas (`DisplaysDBusNames`) no dicen a qué conector pertenecen, solo si son internas (`IsInternal`). El daemon usa la interna si la salida OLED es la del portátil (`eDP`, `LVDS` o `DSI`), o la única que haya si solo hay una salida conectada. En cualquier otro caso no sabe cuál es la OLED, y la entrada lo dice (`available` falso) en lugar de dar el brillo de otra pantalla. Pregunta al aparecer el servicio y al cambiar las pantallas, y después solo sigue `PropertiesChanged`: sin sondeo (RN2). La media pondera cada brillo por el tiempo con una salida OLED encendida y el equipo despierto. La regla de la pantalla interna solo se puede comprobar en hardware real: las salidas del KWin anidado se llaman `Virtual-N`. El historial se guarda al salir el daemon y se carga al arrancar; `since` dice desde cuándo hay datos y `complete`, si cubren el día entero.
- `panel-rest`: con el modo de `org_kde_kwin_dpms` de las salidas OLED; descansan cuando todas ellas están apagadas o desconectadas, haga lo que haga otra pantalla. Con la tapa del portátil cerrada y un monitor LCD encendido, el panel descansa. El tiempo encendida se mide con el reloj monótono, así que una suspensión no cuenta como tiempo encendida, y si dura 10 min cuenta como descanso, igual que 10 min con el daemon parado (sesión cerrada o equipo apagado). El daemon no despierta para llevar la cuenta: la pone al día en cada cambio de la pantalla y en cada `Audit()`. El arreglo pide a KWin que apague las salidas hasta la siguiente entrada. KWin 6.8 las apaga todas juntas aunque se le pida una sola (comprobado en `nested.daemon-audit.displays`), así que con más de una pantalla el botón dice "Apagar todas las pantallas" (`everyScreen`).

### RF7. Pausa

Desde el applet, la CLI y un atajo global: 15 min, 1 h o hasta reanudar. Pensado para trabajo con color. Termina a la hora anunciada aunque el equipo se suspenda entretanto. La pausa no sobrevive al daemon: al volver a arrancar, protege. La CLI está en la fase 2; el applet y el atajo, en la 3.

El atajo («Pausar o reanudar la protección», componente `plasma-oled-care`, acción `toggle-pause`) no trae tecla: se le da en el KCM o en Atajos. Pausa hasta reanudar, o reanuda si ya está en pausa. El daemon lo registra en kglobalaccel por D-Bus, sin `KGlobalAccel` (D9), y conserva la tecla que haya elegido el usuario.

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
| RN2 | El daemon despierta como mucho 1 vez por intervalo de desplazamiento. Excepción: con toda la pantalla atenuada por la guardia, también cada 10 s (RF4) | `check-daemon-wakeups.py` cuenta los cambios de contexto voluntarios de cada hilo |
| RN3 | Muestreo < 2 ms de CPU en el hilo de KWin a 3840x2400 | Temporizador interno, en GPU integrada |
| RN4 | Si el daemon muere, la pantalla se restaura | `ExecStopPost=oledcarectl reset`; `check-daemon-recovery.py` hace `kill -9` y ejecuta lo que dice la unidad instalada |
| RN5 | Si KWin se reinicia, el estado se reaplica | `check-daemon-recovery.py` mata y relanza KWin, también con el socket abierto como hace `kwin_wayland_wrapper` |
| RN6 | Texto nítido a escalas 1, 1.25, 1.5 y 2 | `tests/nested/check-panel.py` y `check-rescale.py` |
| RN7 | Sin red, sin telemetría y sin root | Revisión y `systemd-analyze --user security` |
| RN8 | Desinstalar no deja claves ni efectos cargados | `tests/nested/check-install.py` y, para los ficheros de cada paquete, `tests/packaging/check-package.sh` en la CI |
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

- [x] Pruebas unitarias de detección con EDID reales: OLED declarado, OLED sin declarar (`ATNA60YV02`), LCD y EDID corrupto. También con ASan y UBSan.
- [x] La guardia salta con un inhibidor activo y se restaura con la entrada, ratón o teclado, en menos de 200 ms.
- [x] Con inhibidor, de Wayland o de D-Bus, solo se atenúan los paneles; la pantalla se ajusta si aparece o desaparece durante la guardia.
- [x] 0 fotogramas en reposo durante la guardia. Con un panel real oculto, ni reaparece ni conserva animaciones.
- [x] Tras `kill -9` al daemon, el `ExecStopPost` de la unidad instalada deja la pantalla normal, y `systemd-analyze verify` acepta la unidad.
- [x] systemd ejecuta ese `ExecStopPost` y relanza el daemon, también en plena guardia. Tras varias muertes seguidas, la unidad queda en `failed` con la pantalla normal, y vuelve al reiniciar `graphical-session.target`.
- [x] Reiniciar KWin reaplica el estado, sin reiniciar el daemon.
- [x] El daemon despierta una vez por paso: 3 o 4 veces en 10 min con el intervalo por defecto (RN2).
- [x] El daemon responde mientras el puntero se mueve, y una pausa con hora termina a tiempo aunque el reloj monótono se detenga, como en una suspensión.
- [x] Sin aceleración gráfica, el daemon detecta que KWin no carga el efecto y lo publica en la API D-Bus y en `oledcarectl`, distinto de "no instalado" y de "no activado".

Comprobado el 2026-12-17 en KWin anidado, con la GPU y sin ella (llvmpipe). Cada prueba se ha visto fallar rompiendo la pieza a propósito.

**systemd**: las pruebas no usan el systemd de la sesión, sino que ejecutan a mano lo que dice la unidad. El criterio se comprobó aparte, con un `systemd --user` 262 privado, en una caja aislada y con las restricciones de la unidad. Falta verlo en una sesión real. Con el daemon instalado:

1. `systemctl --user kill --kill-whom=main --signal=SIGKILL oledcared`
2. `journalctl --user -u oledcared -n 20` debe mostrar, por este orden, que el proceso murió, "The screens are back to normal." (o su traducción) y un arranque nuevo un segundo después. El panel se ve un momento a brillo completo.

**Sin comprobar**, porque exige hardware: la lectura de `panel_type`, que un toque en una pantalla táctil termine la guardia y una pausa con una suspensión real (`oledcarectl pause 5m`, suspender más de 5 min, y `oledcarectl status` al volver debe decir que protege).

KWin no carga efectos scripted cuando compone por software (llvmpipe), y no avisa: la composición sigue activa y el efecto figura en la lista. La señal es que `org.kde.kwin.Effects.isEffectSupported("oledcare")` devuelve `false`. La prueba puede ocultar `/dev/dri` al KWin anidado y definir `KWIN_EFFECTS_FORCE_ANIMATIONS=0`.

### Fase 3. Interfaz

KCM, applet, auditoría (RF6) y notificación de confirmación.

- [x] Todo lo que hace la CLI se puede hacer desde el KCM, salvo `reset`, y los cambios se ven al momento. `reset` es la salida de emergencia de `ExecStopPost`, para cuando el daemon no responde; con el daemon en marcha equivale a «Hasta reanudar», que sí está en el KCM. La CLI admite además cualquier duración de pausa; el KCM ofrece las de RF7. Pruebas: `nested.ui.keyboard` (cada control llega al daemon), `nested.ui.preview` (el brillo se ve en pantalla al moverlo y vuelve sin «Aplicar») y `nested.kcm.service`.
- [x] Ningún arreglo se aplica sin pulsarlo, y cada uno indica qué cambia. Pruebas: `nested.daemon-audit` y `nested.plasma.audit` (`Audit()` y las negativas no cambian ningún archivo; aplicar, comprobar y deshacer cada arreglo; sin sitio donde anotar lo anterior, el arreglo se rechaza y no cambia nada) y `nested.ui.keyboard` (abrir la auditoría solo lee; cada arreglo muestra el valor actual y el nuevo).
- [x] Utilizable solo con teclado y con lector de pantalla. Con teclado y por AT-SPI: Tab llega a cada control del KCM, de la auditoría y del applet, todos con nombre (`nested.ui.keyboard`, `nested.plasma.applet`). Con Orca 51 dentro de la caja y sin voz: su registro de depuración muestra que dice el nombre de cada control al recibir el foco (`nested.ui.orca`, que se omite donde no hay Orca). Nadie lo ha escuchado con voz real ni lo ha probado una persona que use lector de pantalla.
- [x] Sin aceleración gráfica, el KCM explica que la protección no puede actuar y por qué, en lugar de mostrarla como activa. Pruebas: `nested.ui.keyboard` y, para el daemon, `nested.daemon-effect.unsupported`, sin GPU.
- [x] Quien no ha leído este documento la encuentra y la entiende. Escribir «OLED» en el lanzador de un `plasmashell` real encuentra el módulo y Intro lo abre, con prefijo de usuario y `externalmodule` y con el plugin en una ruta de Qt (`nested.plasma.launcher.user`, `nested.plasma.launcher.package`). La primera vez, una notificación lleva a la configuración (`nested.daemon-question`). Cada sección tiene su frase y Orca la lee (`nested.ui.orca`). Sin comprobar: que la notificación y su botón se vean así en el Plasma real, donde la caja usa un servidor simulado y un `systemd-run` de mentira; que `systemd-run` saca al módulo de las restricciones de la unidad se comprobó a mano con dos unidades transitorias.

### Fase 4. Publicación 1.0

PKGBUILD, RPM y DEB; README con capturas; validación en hardware real.

- [x] Instalación y desinstalación limpias en Arch, Fedora y Kubuntu. Lo prueba `tests/packaging/check-package.sh` en la CI, en dos pasos. En un contenedor de cada distribución construye el paquete con las herramientas nativas. En otro contenedor nuevo, sin Plasma ni herramientas de compilación, lo instala y comprueba que con él han llegado las bibliotecas de lo que ejecuta la unidad, los programas que arranca y los módulos QML que importa la interfaz. Después lo desinstala y falla si queda algún fichero del paquete o con su nombre, o si instalarlo y desinstalarlo otra vez cambia qué rutas hay en `/usr` o `/etc` (no compara el contenido de los ficheros). Que al parar el servicio no queden claves en `kwinrc` lo prueba `nested.install`. Falta instalarlo en una máquina real, en las tres distribuciones: en el contenedor no hay sesión de Plasma, y el portátil de desarrollo (CachyOS, basado en Arch) lo usa compilado desde el código. Kubuntu 26.04 trae Plasma 6.6.7, y todo lo demás se ha comprobado solo en KWin 6.8.4.
- [ ] Probado en al menos un portátil y un monitor externo OLED, y en GPU Intel, AMD y NVIDIA. Hasta ahora, un solo portátil.
- [ ] *Direct scanout* verificado en un juego a pantalla completa.

La versión 0.9.0 se publica con los dos últimos criterios abiertos. La 1.0 espera a esos informes de hardware. La versión está escrita a mano en seis ficheros; la prueba `versions` falla si no coinciden.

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
LICENSES/        GPL-2.0-or-later, y CC-BY-4.0 para los EDID de prueba
.github/         CI
README.md        presentación del proyecto, en inglés
LICENSE          copia de la GPL, para que GitHub reconozca la licencia
docs/            SPEC.md, RESEARCH.md; index.html e img/ son la página pública (GitHub Pages), en inglés
po/              traducciones (Messages.sh extrae los textos)
data/            panels.json, unidad systemd, icono, metainfo de AppStream
src/effect/      efecto JS (metadata.json, contents/)
src/daemon/      oledcared
src/ctl/         oledcarectl
src/kcm/         módulo de Preferencias
src/applet/      applet de bandeja
src/sense/       plugin C++ (opción CMake BUILD_SENSE)
src/common/      detección, configuración, modelos
tests/unit/      Qt Test
tests/nested/    pruebas en KWin virtual
tests/packaging/ prueba de los paquetes; solo corre en los contenedores de la CI
packaging/       arch, rpm, deb
spikes/          solo effect-cpp, prueba de concepto del muestreo; se borra al cerrar la fase 5
```

## 10. Riesgos

| Riesgo | Mitigación |
|---|---|
| El *scanout* bloqueado perjudica a juegos (confirmado en el binario, no medido en pantalla) | RF5 y verificación en hardware en la fase 4 |
| Otro efecto de KWin borra `WindowForceBlurRole` y el panel desplazado pierde el desenfoque | El efecto lo repone; `check-plasma-blur.py` lo comprueba tras ocultar el panel y tras cambiar de escritorio |
| Mientras hay un panel desplazado, KWin repinta la pantalla entera en cada fotograma, no solo lo que cambia (leído en la fuente, sin medir) | Medir el consumo en hardware en la fase 4. En reposo no hay fotogramas |
| Sin aceleración gráfica (máquina virtual, driver ausente) KWin no carga el efecto, y no hay ningún aviso: el usuario se cree protegido | El daemon lo detecta, `oledcarectl status` lo explica y la interfaz lo hará en la fase 3 |
| Conflicto con otros efectos que cambian el brillo, como `diminactive` | Detectarlo y avisar en el KCM |
| La API de efectos cambia en Plasma futuras | El núcleo usa solo API scripted; CI contra la versión estable y la de desarrollo |
| Falso positivo al detectar un LCD | Solo se pierde algo de brillo en el panel; se corrige con un clic |
| Un vídeo arranca solo durante la guardia y se ve hasta 11 s al 70 % | Es el precio de no preguntar a KWin más a menudo. Cualquier entrada lo restaura |
| El usuario cree que elimina el burn-in | Textos honestos (principio 4) |

## 11. Pendiente de decidir

- Nombre público y dominio inverso definitivo para D-Bus; `org.plasmaoledcare` es provisional.
- Si se propone a KDE como parte de Plasma después de la 1.0.
