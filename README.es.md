# Kit

[English](README.md) · **Español**

[![CI sin conexión](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml/badge.svg)](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml)

<a id="a-toolset-of-skills-for-coding-agents"></a>

**Planifica con Kit. Entrega con Orbi.**

Kit ofrece skills de planificación para **Pi**, **Claude Code** y **Codex**. Kit investiga, decide y descompone la intención aceptada en
**GitHub Issues** completos, que forman el backlog ejecutable. **Orbi** es un proyecto de entrega
independiente, no el ejecutor incluido en Kit: usa Pi para implementar y probar, abre PRs,
obtiene una revisión independiente y aplica las compuertas de merge. La planificación termina después de la publicación.

![Flujo conceptual: planificación con Kit hacia GitHub Issues, entrega con Orbi y Pi hacia PR, revisión y compuertas de merge](assets/readme/workflow.svg)

**Flujo conceptual, no evidencia de entrega real:** planificación con Kit → GitHub
Issues completos → implementación y pruebas con Orbi/Pi → PR, revisión independiente y compuertas de merge.

[Instalación](#instalación) · [Primer uso](#primer-uso-en-tu-proyecto) ·
[Uso de Orbi](#uso-de-orbi) · [Flujo de desarrollo](#flujo-de-desarrollo-nativo-de-github) ·
[Skills](#las-skills) · [Seguridad](#seguridad-antes-de-instalar) · [Documentación](#documentación)

[Los comandos explícitos del ciclo de vida de Orbi](#uso-de-orbi) autorizan la activación después de las
comprobaciones técnicas. Publicar un issue no autoriza la activación, y la activación no
califica la entrega real. Conserva el trabajo existente y la evidencia de recuperación.

## Instalación

> **Antes de instalar:** No des credenciales de producción a los agentes desatendidos.
> Revisa las [notas de seguridad](#seguridad-antes-de-instalar).

Empieza con Pi, Claude Code o Codex y configura el modelo de ese host. Estos son los
destinos compatibles. Paseo puede alojar cualquiera de los tres agentes portables.

| Host del agente de código | Paquete | Flujo de ejemplo |
| --- | --- | --- |
| **Pi** | Paquete Git | `/plan-with-me` |
| **Claude Code** | Plugin del marketplace | `/kit:plan-with-me` |
| **Codex** | Plugin del marketplace | `$kit:plan-with-me` |
| **OpenCode** | Comandos de planificación opcionales | `/plan-with-me`, `/plan-for-me` |

Para usar las skills dentro de Paseo, instala
Kit en el host del agente de código y luego ejecuta ese agente en un workspace de Paseo.

Pi-Bolt es una compilación nativa de Pi. Ejecuta los mismos comandos y lee la misma
configuración de `~/.pi/agent` y los mismos paquetes de Pi, así que una sola instalación de Kit sirve para ambos.

### Pi

Para un Pi estándar que ya instalaste tú (Kit no instala el Pi estándar):

```sh
pi install git:github.com/TrebuchetDynamics/kit
```

Pi-Bolt es el único harness de Pi que instala Kit. Desde un checkout de Kit, ejecuta
`./install.sh --only pi-bolt,pi`: primero instala o actualiza Pi-Bolt y luego instala
y habilita el paquete de Kit a través de ese ejecutable de destino. `--only pi`
requiere un Pi-Bolt utilizable en el directorio de binarios de Kit; nunca ejecuta el Pi estándar ni
recurre a una CLI del PATH. Consulta [instalación y recuperación del paquete](docs/installation.md#pi-harness-bootstrap).

### Claude Code

```sh
claude plugin marketplace add TrebuchetDynamics/kit
claude plugin install kit@kit
```

### Codex

Requiere una CLI con soporte de plugins:

```sh
codex plugin marketplace add TrebuchetDynamics/kit --ref main
codex plugin add kit@kit-marketplace
```

### OpenCode

Desde un checkout persistente de Kit, ejecuta `python3 adapters/opencode/install.py` una vez.
Inicia una nueva sesión de OpenCode en tu proyecto, también cuando uses OpenCode
a través de T3 Code. Consulta la [configuración global de comandos](docs/cross-host.md#opencode)
para ver las rutas de instalación y la desinstalación.

### Paseo

Usa las skills de Kit dentro de una sesión de Pi, Claude Code o Codex alojada en Paseo.
Kit ya no incluye un plugin ejecutor de Paseo ni un panel de Orbi.

<a id="hermes-optional"></a>

Kit ya no es compatible con Hermes. Una instalación anterior de Hermes se deja sin cambios; consulta
[desinstalación](docs/uninstall.md#earlier-hermes-installs).

Reinicia la sesión de tu host para que detecte las skills instaladas. Consulta la
[guía multi-host](docs/cross-host.md) para ver los comandos de recarga, las actualizaciones y la desinstalación.

## Primer uso en tu proyecto

Inicia el host que instalaste (`pi-bolt`, `claude` o `codex`). Primero pide la
referencia de acciones de Orbi de solo lectura. No necesitas un repositorio ni un despliegue:

| Host | Ayuda de solo lectura |
| --- | --- |
| Pi | `/orbi help` |
| Claude Code | `/kit:orbi help` |
| Codex | `$kit:orbi help` |

Resultado esperado: las acciones compatibles, sus efectos y sus límites, sin lecturas ni escrituras
en el despliegue. Para elegir una skill de planificación, usa `/ask-kit` en Pi,
`/kit:ask-kit` en Claude Code o `$kit:ask-kit` en Codex.

Después, abre **tu proyecto**, no este checkout, y prueba el comando de solo preguntas:

```text
/plan-with-me questions only: help me clarify a caching improvement; ask one question, then stop
```

Claude Code usa `/kit:plan-with-me`; Codex usa `$kit:plan-with-me`. Los hosts
portables resuelven la misma skill.

Primer éxito esperado: una pregunta relevante y ningún cambio en archivos. Esta es una
comprobación rápida real **que haces tú**, no un resultado establecido por pruebas automatizadas. Continúa
con la [entrevista solo del núcleo](docs/onboarding.md#core-only-requirements-interview) o
el [ejercicio del flujo completo](docs/onboarding.md#optional-see-decisions-become-a-task).

## Flujo de desarrollo nativo de GitHub

1. **Planificar:** `/plan-with-me` resuelve la intención que falta; `/plan-for-me` investiga y
   decide dentro del alcance aceptado. Ambos publican GitHub Issues completos.
2. **Publicar:** crea los issues para workers bajo `ai-planning` y el trabajo exclusivo para personas bajo
   `owner-task`. Enlaza las dependencias nativas `blockedBy` y los sub-issues opcionales `ai-epic`,
   verifica y, al final, agrega `ai-ready` a los issues para workers que sean elegibles.
3. **Entregar:** un despliegue de Orbi por repositorio se encarga de Pi → pruebas → PR → revisión
   independiente → compuertas de merge.
4. **Observar:** GitHub Issues/PRs y los comandos de solo lectura
   `orbi status`/`orbi doctor` ([uso](#uso-de-orbi)).
5. **Conciliar:** `/docs-sync` actualiza los requisitos actuales y la evidencia de los issues sin
   duplicar el backlog ni reiniciar un planificador.

Los issues ordinarios usan `ai-ready` por defecto, sin importar quién sea el autor. Publica la preparación al final,
cuando ya existan el contenido completo y los prerrequisitos nativos `blockedBy`. Las tareas del propietario,
los epics, las pausas explícitas y la planificación incompleta no se despachan. Un despliegue
de Orbi existente puede tomar de inmediato los issues que acaban de quedar listos, pero una etiqueta no es
la toma del issue, ni pruebas aprobadas, ni revisión independiente, ni un merge protegido.

**La activación no reemplaza las compuertas de entrega.** Mantén credenciales con alcance limitado, la protección
de ramas existente y la CI obligatoria estricta, la revisión independiente,
los controles de cambios sensibles y la aceptación exclusiva de personas. El despacho no los reemplaza.
La protección de ramas no es un prerrequisito de setup/start de Kit.
Consulta [publicación, migración y despliegue](docs/github-native.md).

### Uso de Orbi

La protección de ramas no es un prerrequisito de setup/start de Kit. Las ramas conocidas sin protección
y los HTTP 403 que solo afectan a la protección son informativos, no bloquean la planificación; un 403
deja los detalles de protección como desconocidos, no como ausentes. Un setup/start autorizado usa la ruta
de activación normal sin modo solo PR, sin opt-in especial, sin reparar la protección, sin un plan de pago de GitHub,
sin actualizar ni probar el motor y sin una segunda aprobación por ese motivo. La autenticación,
el acceso al repositorio, la propiedad y las demás comprobaciones técnicas siguen aplicando.
Las protecciones, la CI, la revisión y los requisitos de merge existentes no cambian. El arranque
no es un merge exitoso ni una calificación real; prepare-only y dry-run nunca activan.
Consulta [diagnóstico de protección](docs/github-native.md#read-protection-diagnostics-safely).

Un despliegue de Orbi es dueño de un repositorio. `install.sh` con Orbi seleccionado autoriza
la actualización y la activación de los despliegues locales de Linux verificados. Usa `--skip orbi` para
no tocarlos, también cuando están en pausa. La activación requiere una propiedad verificada de las unidades y
los archivos, un pin de versión validado y que `orbi check` pase.

Usa `/orbi [status|version|setup|start|update|stop|prune|now|help]` en Pi, `/kit:orbi` en Claude
Code o `$kit:orbi` en Codex. La [skill de Orbi](skills/orbi/SKILL.md) ofrece:

| Acción | Efecto y límite |
| --- | --- |
| Invocación de la skill sin argumentos o `status` | Estado de solo lectura del repositorio, que incluye el uso de disco de los worktrees y la última acción del ciclo de vida de Kit registrada; la evidencia que falta se marca como no disponible, no como una cola vacía. |
| `version` | Versión/revisión de solo lectura del motor del despliegue seleccionado y su evidencia de verificación, sin el estado completo ni sondeos de la CLI global. |
| `help` | Referencia de acciones de solo lectura, sin repositorio ni despliegue. |
| `setup` | Arranca por defecto: equivale a `start`, y prepara y valida si no existe. |
| `setup --prepare-only` | Prepara el código fuente/la configuración sin planificar ni activar timers (`setup` del helper directo). |
| `start` | El comando autoriza la planificación después de las comprobaciones: prepara si no existe; si existe, detiene el trabajo propio según haga falta, sincroniza, fija y valida la versión más reciente, y luego repara las unidades e inicia la planificación. No hace cambios si ya está al día y todos los timers configurados están habilitados y activos. |
| `update` | `update` sin opciones autoriza el mantenimiento y la activación, incluso después de un `stop` anterior. Deshabilita los timers propios, cancela los arranques en cola y detiene los workers propios; luego fija y valida la versión oficial más reciente antes de iniciar la planificación. `update --stop` actualiza y deja la planificación detenida. No es `/update-kit`. |
| `stop` | Deshabilita los timers propios, cancela los arranques en cola y detiene los workers propios a través de systemd. Reporta `stopped` después de verificar la inactividad. |
| `prune` | En Linux, muestra una vista previa de los worktrees de tareas de Orbi terminados y verificados, y de las plantillas de unidades de usuario obsoletas y no cargadas. Usa `prune --apply` para eliminar los candidatos. Consulta [comprobaciones de seguridad de prune](skills/orbi/references/lifecycle.md#prune). |
| `now [#N]` | Esta sesión reclama el issue que Orbi tomaría a continuación (o el issue N), lo implementa en la rama de entrega de Orbi y abre su PR; después entrega el PR a Orbi para la revisión independiente y el merge. `now --dry-run` solo muestra el issue. Consulta [entrega desde la sesión](skills/orbi/references/now.md). |

Linux admite cambios del ciclo de vida. macOS solo admite status, version y help.
Nunca ejecutes `orbi` sin argumentos para inspeccionar: ejecuta un tick del Runner, no el estado.

Actualiza la versión e inicia la planificación con un solo comando (sin stop ni start por separado):

```text
/orbi update --dry-run
/orbi update
```

Desde cualquier directorio, usa `/orbi update --config /path/to/orbi.toml` para seleccionar el
checkout declarado en esa configuración. Agrega `--wait` para dejar que los workers terminen en lugar de
interrumpirlos. Si queda trabajo después de 30 minutos, la planificación sigue en pausa y
no se aplica ninguna actualización. Update solo sincroniza después de verificar la inactividad y habilita
los timers configurados solo después de la validación y de las comprobaciones técnicas de start. Usa `--stop`
para dejar la planificación detenida y omitir la actualización de unidades que activa.
Para actualizar todos los despliegues locales detectables sin detener workers activos,
usa `/orbi update all`. El presupuesto compartido de vaciado es de dos horas por defecto; las actualizaciones
completadas restauran la planificación previa de cada despliegue, en ejecución o detenida. Consulta el
[recibo por despliegue y la recuperación pendiente](skills/orbi/references/lifecycle.md#fleet-update).

La CLI upstream sigue disponible para diagnóstico:

```sh
orbi check  --config /path/to/orbi.toml   # configuration and provider checks
orbi status --config /path/to/orbi.toml   # current delivery state
orbi doctor --config /path/to/orbi.toml   # read-only diagnostics
```

`orbi setup` y `orbi install-units` de upstream pueden activar timers. Prefiere la
skill de ciclo de vida de Kit con `setup --prepare-only` para una preparación que no active nada.
Los despliegues usan un checkout separado. Instalar solo la CLI no inicia
workers ni califica la entrega.

Lee [despliegue nativo de GitHub](docs/github-native.md#one-repository-per-deployment)
y la [referencia actual del ciclo de vida](skills/orbi/references/lifecycle.md) para ver los
prerrequisitos y la preparación. Para un primer despliegue, proporciona metadatos del proveedor de Pi
sin credenciales con `--pi-providers PATH --pi-provider ID --pi-model ID` y
`--pi-thinking LEVEL` opcional, o reutiliza una selección verificada de un despliegue
visible; consulta [bootstrap del proveedor](skills/orbi/references/lifecycle.md#first-deployment-provider-bootstrap).
Para proveedores con autenticación almacenada, la autenticación de Pi ya debe funcionar. Los catálogos personalizados
con referencias declaradas de claves/encabezados requieren valores de entorno del despliegue listos para el servicio,
no claves que solo existen en la shell; setup no automatiza el inicio de sesión ni garantiza el aprovisionamiento. Las configuraciones nuevas derivan `git_transport` del origen SSH/HTTPS verificado
sin reescribirlo. Con `setup --prepare-only`, se conservan las selecciones y los pines existentes.

La nueva configuración del ciclo de vida usa **Pi-Bolt** por defecto, que ya debe estar instalado en el
PATH de quien lo invoca; `--harness pi` selecciona explícitamente el Pi estándar para un setup nuevo o para la preparación de un start sin despliegue. No hay instalación
automática del harness ni un recurso alternativo silencioso. Setup/status/start identifican la selección
configurada y la evidencia del ejecutable en `deployment.harness`, no el uso medido por un
worker en ejecución. Los despliegues existentes no se migran en silencio. Consulta
[selección del harness y evidencia](skills/orbi/references/lifecycle.md#harness-selection-and-evidence)
para ver el enrutamiento local del despliegue, el rechazo por desviación, las referencias de credenciales del servicio y
la compatibilidad real no verificada.

Un `/orbi setup` autorizado arranca por defecto y usa la misma ruta que `start`
para preparar y activar en una sola invocación (sin segunda aprobación una vez que hay evidencia de las compuertas):

```text
/orbi setup --dry-run --pi-providers /path/to/models.json --pi-provider PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID
/orbi setup --pi-providers /path/to/models.json --pi-provider PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID
```

Reemplaza los marcadores con los IDs/rutas publicados del catálogo. La vista previa comprueba los prerrequisitos
sin escribir y pospone de forma explícita las comprobaciones de validación/activación que dependen del staging.
La preparación real debe validar antes de activar. Los destinos existentes válidos/activos
omiten la preparación; omite los selectores de bootstrap/harness en los arranques siguientes. Un `--config`
explícito debe existir; los destinos parciales/ajenos no cuentan como ausentes. Los resultados guardan
`preparation.state` por separado de la activación y de la calificación real. `/orbi help`
ofrece ejemplos de setup/Pi estándar/status/stop y recuperación específica; los slots configurados
y la evidencia del harness no son capacidad habilitada ni prueba de procesos en ejecución.

Si la preparación se interrumpe, sigue la [recuperación ante fallos parciales](skills/orbi/references/lifecycle.md#partial-failure-and-recovery).
La [ruta acotada `--resume-setup`](skills/orbi/references/lifecycle.md#explicit-bounded-legacy-resume)
es solo para el archivo de proveedor local del despliegue que falta en una configuración existente, con
`setup --prepare-only --resume-setup`, `--config PATH` y entradas de proveedor que coincidan;
sin `--prepare-only`, la reanudación pública se rechaza antes de cualquier cambio y se muestra el
comando corregido. Los demás estados incompletos requieren una reparación deliberada.
`setup --prepare-only` no activa la planificación ni califica la recuperación, el aislamiento o
la entrega reales. `setup` del helper directo de Python sigue sin activar nada; `--prepare-only` es solo un
flag público de la skill. Las comprobaciones de activación fallidas o desconocidas nombran el bloqueo y la siguiente acción
segura, nunca un éxito silencioso de solo preparación. Mantén las credenciales fuera de Git y conserva los workers y el estado de recuperación.

<details>
<summary><strong>Instala todos los componentes de host y CLI disponibles a la vez</strong></summary>

Desde un checkout, `install.sh` instala todos los componentes disponibles y muestra el progreso en vivo:
el paquete de Pi, el ejecutable nativo de Pi Pi-Bolt, la CLI de Orbi, el lanzador de tmux `tx`
y los plugins de Claude Code y Codex con sus conjuntos completos de skills. Un host de plugins cuya CLI falta se omite y se explica el motivo; cada elemento
de plugin ejecuta el comando de instalación propio de ese host. Pi-Bolt se instala primero y su
ejecutable de destino verificado instala el paquete de Pi de Kit. `tx` conserva un `~/.tmux.conf` existente.

```sh
git clone https://github.com/TrebuchetDynamics/kit && cd kit
./install.sh                    # full suite with live output
./install.sh --menu             # arrows, Space toggles, Enter installs
./install.sh --dry-run          # preview the full suite without installing
./install.sh --only pi,tx --dry-run
```

Las ejecuciones normales de `./install.sh` y `./install.sh update` primero requieren un
`git pull --ff-only` exitoso desde el upstream configurado del checkout. Los cambios en staging, sin staging y
los archivos sin seguimiento no ignorados se guardan con `git stash push --include-untracked`
antes del pull; los archivos ignorados se quedan en su lugar. El instalador imprime de inmediato el
ID de objeto completo del stash y un comando `git -C <checkout> stash apply --index <object-id>` con comillas para la shell,
incluso con `--quiet`. Guarda ese comando para la recuperación manual: sigue apuntando
al mismo stash aunque se agreguen stashes más nuevos. Kit nunca aplica ni elimina el stash,
ni siquiera después de un éxito. Si se guardaron cambios en el stash o HEAD avanzó, el instalador en disco se
vuelve a ejecutar una vez antes de instalar. Al final de una ejecución que no es vista previa (incluido
`--no-pull`), el instalador lista solo los stashes propios que conservó. Marca un stash como
`already upstream` cuando sus cambios guardados ya están en el `HEAD` del checkout,
e imprime un comando para inspeccionarlo y un comando manual para descartarlo. Vuelve a comprobar el ID
del stash antes de descartarlo: `stash@{N}` puede cambiar. Para los stashes del instalador que no se confirmaron
en upstream, imprime comandos de inspección y recuperación. La clasificación usa
Git 2.40 o posterior; si una comparación falla, el reporte muestra el motivo y omite
el comando para descartar. Kit nunca descarta ni aplica ningún stash.

Si el directorio común de Git de un checkout con cambios registra otro escritor interactivo
que no se confirmó como inactivo, el instalador nombra la sesión y se detiene sin
hacer stash ni instalar. Espera a que la sesión termine, pide a quien la tiene que haga commit
de los cambios o vuelve a intentar con `--no-pull`.

Un checkout de Git sin un upstream utilizable, o un fallo de status/stash/pull (incluido
un historial divergente), se detiene antes de instalar cualquier componente o reiniciar cualquier servicio. Resuelve
el error de Git reportado o configura la rama de seguimiento y vuelve a intentar; cualquier stash
creado sigue disponible para la recuperación manual. Las versiones desempaquetadas que no son de Git siguen funcionando.
`--no-pull` o `KIT_INSTALL_NO_PULL=1` instala explícitamente el checkout tal como está, sin
stash ni pull. `--help`, `--list` y `--dry-run` nunca hacen stash ni pull.

`--full` (`--all`) es el valor por defecto. La salida muestra el encabezado de cada componente, la salida propia
de la herramienta del host, el resultado y su tiempo; agrega `--verbose` (`-v`) para ver los contratos
de cada paso, los comandos de helpers, cada decisión sobre servicios y los pasos completados del despliegue de Orbi. Los hosts faltantes distintos de Pi
se omiten, mientras que un host faltante que se pide explícitamente, como `--only codex`,
falla. El modo de vista previa no instala nada. Ambos puntos de entrada buscan actualizaciones en cada
ejecución según las políticas existentes de origen/pin.
Solo los cambios completos en los payloads instalados o en la configuración efectiva pueden reiniciar un consumidor activo comprobado, una vez.
Fuera de la actualización explícita de la flota de Orbi descrita abajo, los payloads sin cambios no solicitan reinicios de servicios y los servicios en pausa o detenidos no se tocan. Los servicios no relacionados no se reinician.
Ante una entrada desconocida o evidencia de propiedad desconocida, el proceso se detiene con una siguiente acción manual.
Consulta [alcance de reinicios y manejo de fallos](docs/installation.md#full-suite-from-a-checkout).
Kit ya no es compatible con Hermes; `--only hermes` falla y no cambia nada.

Orbi se incluye por defecto; usa `./install.sh --only orbi` o `--skip orbi`.
La CLI `orbi` se lleva a la versión estable oficial más reciente de
[orbi-build/orbi](https://github.com/orbi-build/orbi), que se resuelve en cada ejecución,
con `uv` y Python 3.14 (primero deben estar instalados `uv` y Git).
Con despliegues existentes en Linux, seleccionar Orbi detiene el trabajo local verificado de systemd
sin esperar a que se vacíe de forma natural, fija y comprueba la versión estable
más reciente y restaura la planificación, incluso en despliegues en pausa. Si todos los despliegues
ya están al día con sus timers activos, no cambia nada y los workers en ejecución continúan.
El comando de instalación autoriza ese reinicio. Una cobertura o propiedad incompleta
detiene el componente de Orbi antes de cualquier tiempo de inactividad; macOS no actualiza los despliegues.
Sin un despliegue, Kit conserva una CLI que funcione o la instala sin setup.
Consulta [instalación de Orbi y actualización de despliegues](docs/installation.md#orbi-cli).

Pi-Bolt se incluye por defecto; usa `./install.sh --only pi-bolt` o `--skip pi-bolt`.
Instala la compilación nativa de Pi de upstream a través del
[instalador oficial](https://pi-bolt.opensec.in/install.sh) y enlaza `pi-bolt` en el
directorio de binarios de Kit. Cada instalación y cada `./install.sh update` comprueban primero los metadatos de la versión
de upstream: una compilación sana que coincide con la versión, la plataforma/variante,
la raíz de instalación, el canal y el enlace seleccionado solicitados se reporta como actualizada, sin descargar
ni reinstalar el payload nativo. Una comprobación de versión fallida conserva la instalación
y reporta una acción para reintentar; las compilaciones ausentes, obsoletas o no comprobadas usan el instalador
oficial. Esa ejecución no es interactiva y no instala extensiones opcionales. Consulta [instalación de Pi-Bolt](docs/installation.md#pi-bolt-native-executable).

Cada instalación actualiza el paquete de Pi instalado con `pi-bolt update`, y lo mismo hace
`./install.sh update`: un conjunto de carpetas de skills que parece completo no prueba que el contenido
esté actualizado, así que conservar el paquete nunca es una opción. La conciliación de la configuración sigue ejecutándose,
seguida de las decisiones sobre servicios basadas en cambios.

</details>

## Las skills

Ejecutas una skill escribiendo su comando, o un flujo te la pasa. La única
excepción es [`/ladybird`](skills/ladybird/SKILL.md): los agentes la cargan por su cuenta cuando una tarea necesita una
página renderizada. Cada skill indica sus propios límites y qué significa "terminado". ¿No sabes
cuál te sirve? Pregunta a [`/ask-kit`](skills/ask-kit/SKILL.md).

Todas las skills usan el [contrato de frescura según el modo](skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership):
el trabajo de solo lectura y de planificación no hace fetch ni sincroniza Git.

### Planificar y decidir

| Comando | Qué hace |
| --- | --- |
| [`/plan-with-me`](skills/plan-with-me/SKILL.md) | Aclara la intención en conjunto y luego publica GitHub Issues completos. |
| [`/plan-for-me`](skills/plan-for-me/SKILL.md) | Investiga y publica GitHub Issues completos sin entrevista. |
| [`/grilling`](skills/grilling/SKILL.md) | Pone a prueba una idea en rondas, con una recomendación por pregunta. |
| [`/grill-with-docs`](skills/grill-with-docs/SKILL.md) | La misma entrevista, y registra lo que se decide como ADRs y términos del glosario. |
| [`/grill-me`](skills/grill-me/SKILL.md) | Cuestiona un plan que ya existe. |

### Construir y entregar

| Comando | Qué hace |
| --- | --- |
| [`/100x`](skills/100x/SKILL.md) | Construye y revisa un prototipo en esta sesión con la CLI 100x instalada por separado (0.1.1). |
| [`/goal`](skills/goal/SKILL.md) | Mantiene vivo un objetivo hasta que la evidencia demuestre que está terminado. |
| [`/lgtm`](skills/lgtm/SKILL.md) | Acepta la última recomendación y continúa. |
| [`/git-commit-push`](skills/git-commit-push/SKILL.md) | Hace commit de la rama actual, sincroniza y hace push a su upstream verificado. `pull`/`sync`/`merge` solo integra, y `all` explícito recorre los worktrees terminados. |
| [`/push`](skills/push/SKILL.md) | Guarda los cambios elegibles solo en el checkout desde donde se invoca, hace pull de `main` verificado y entrega a `main`. |
| [`/apk-get`](skills/apk-get/SKILL.md) | Encuentra la app, compila un APK de release ARM64 y lo sube con `s3upload`. |

`/push` no inspecciona, guarda ni integra otros worktrees locales; usa
`/git-commit-push all` explícito para el recorrido existente. Incluye los cambios de Orbi ya fusionados en upstream
y el trabajo dentro del alcance de otros autores, y reporta los issues/PRs abiertos de Orbi
sin tomar el control de su ruta de revisión. El trabajo activo o desconocido no se toca.

### Revisar y mejorar el código

| Comando | Qué hace |
| --- | --- |
| [`/bug-harvest`](skills/bug-harvest/SKILL.md) | Busca defectos respaldados por evidencia, un candidato a la vez. |
| [`/state-machine`](skills/state-machine/SKILL.md) | Mapea transiciones inseguras y publica los issues justificados. Pi: `/skill:state-machine`; consulta [otros hosts y uso](docs/workflows.md#state-machine). |
| [`/test-optimizer`](skills/test-optimizer/SKILL.md) | Publica reducciones justificadas de la suite como issues de GitHub para Orbi. |
| [`/unused-code`](skills/unused-code/SKILL.md) | Elimina código cuya inaccesibilidad está demostrada. |
| [`/improve-codebase-architecture`](skills/improve-codebase-architecture/SKILL.md) | Expone desperdicio y bugs; verifica las correcciones pedidas explícitamente. |
| [`/autonomous-codebase-improver`](skills/autonomous-codebase-improver/SKILL.md) | Trabaja varias líneas de mejora en una sola campaña. |
| [`/split-folder`](skills/split-folder/SKILL.md) | Reorganiza una carpeta sin cambiar el comportamiento. |
| [`/graphify`](adapters/skills/graphify/SKILL.md) | Consulta un grafo de código local antes de leer muchos archivos. |

### Mantenlo simple (Ponytail)

| Comando | Qué hace |
| --- | --- |
| [`/ponytail`](skills/ponytail/SKILL.md) | Elige un nivel de simplicidad. |
| [`/ponytail-review`](skills/ponytail-review/SKILL.md) | Revisa un cambio y el código con el que se conecta. |
| [`/ponytail-audit`](skills/ponytail-audit/SKILL.md) | Audita un repositorio o una carpeta. |
| [`/ponytail-debt`](skills/ponytail-debt/SKILL.md) | Comprueba los disparadores de revisión y publica los issues elegibles de deuda por atajos; con no-write explícito, solo reporta. |
| [`/ponytail-gain`](skills/ponytail-gain/SKILL.md) | Muestra los resultados de benchmarks de Ponytail de upstream. |
| [`/ponytail-help`](skills/ponytail-help/SKILL.md) | Explica los comandos de Ponytail incluidos. |

### Investigación y el navegador

| Comando | Qué hace |
| --- | --- |
| [`/autoresearch`](skills/autoresearch/SKILL.md) | Investigación acotada o un ciclo de experimentos medidos. |
| [`/ladybird`](skills/ladybird/SKILL.md) | Lee, captura o controla una página con Ladybird headless. `./install.sh` instala el navegador. |
| [`/responsive-screenshots`](skills/responsive-screenshots/SKILL.md) | Captura páginas en distintos breakpoints y reporta desbordamientos. |

### Revisión y diseño de UI

| Comando | Qué hace |
| --- | --- |
| [`/ui-taste`](skills/ui-taste/SKILL.md), [`/impeccable`](skills/impeccable/SKILL.md) | [Publican hallazgos de UI accionables](docs/workflows.md#ui-findings); las solicitudes explícitas de diseño/edición mantienen sus playbooks. `/ui-taste` es la opción por defecto para trabajo de UI sin nombre. |
| [`/unslop`](skills/unslop/SKILL.md) | Audita patrones de UI genéricos y publica issues de GitHub con alcance definido para Orbi. Prueba `/unslop review the checkout flow on mobile`. |
| [`/tastemaker`](skills/tastemaker/SKILL.md) | Estudia referencias visuales, audita sin editar o escribe briefs de composición. |
| [`/dembrandt`](skills/dembrandt/SKILL.md) | Trabaja dentro de un lenguaje de diseño existente o mide de forma explícita los tokens de un sitio. Consulta [flujos de referencia y prerrequisitos](docs/workflows.md#visual-reference-workflows). |
| [`/forever-components`](skills/forever-components/SKILL.md) | Preselecciona de forma explícita componentes de Forever y adapta las fuentes fijadas seleccionadas a las restricciones de diseño de tu proyecto. |
| [`/styleseed`](skills/styleseed/SKILL.md) | Crea y mantiene un sistema de diseño del proyecto. Consulta [flujos de diseño y comprobaciones en tiempo de ejecución](docs/workflows.md#brand-identity-and-design-systems). |
| [`/brand-identity`](skills/brand-identity/SKILL.md) | Compara direcciones de marca y exporta el kit de marca seleccionado. |

### Movimiento, 3D, arte y juegos

| Comando | Qué hace |
| --- | --- |
| [`/genjutsu`](skills/genjutsu/SKILL.md) | Diseña el movimiento de las interacciones con el stack existente del proyecto. |
| [`/motion-graphics`](skills/motion-graphics/SKILL.md) | Construye líneas de tiempo y [verifica los fotogramas renderizados mediante búsqueda](docs/workflows.md#motion-workflows). |
| [`/open-3d`](skills/open-3d/SKILL.md) | Construye escenas 3D procedurales para el navegador, comprueba los viewports y captura video verificado. |
| [`/procedural-drawing`](skills/procedural-drawing/SKILL.md) | Dibuja ilustraciones renderizadas por CPU a partir de un estilo seleccionado. |
| [`/genart`](skills/genart/SKILL.md) | Crea arte generativo con semilla y [comprueba la repetibilidad de Canvas en local](skills/genart/canvas.md). La verificación de SVG es manual. |
| [`/sakurai`](skills/sakurai/SKILL.md) | Remite a la guía de diseño de juegos de Sakurai y a 14 referencias de categorías en japonés en línea; el texto de upstream no se incluye sin un permiso de redistribución. |

### Documentación e instrucciones para agentes

| Comando | Qué hace |
| --- | --- |
| [`/docs-sync`](skills/docs-sync/SKILL.md) | Mantiene la documentación y los traspasos en issues de GitHub a partir del código fuente actual. |
| [`/agents-md-generator`](skills/agents-md-generator/SKILL.md) | [Renueva ambas instrucciones raíz, audita o actualiza reglas con alcance](docs/workflows.md#repository-instruction-reconciliation). La invocación en Pi sin argumentos reescribe `AGENTS.md` y `CLAUDE.md`; `audit` es de solo lectura. Claude Code: `/kit:agents-md-generator`; Codex: `$kit:agents-md-generator`. |
| [`/writing-for-agents`](skills/writing-for-agents/SKILL.md) | Mejora la redacción y la estructura de las skills y de la documentación para agentes. |
| [`/beautify-github-readme`](skills/beautify-github-readme/SKILL.md) | Audita las rutas de lectura y publica issues verificados; las solicitudes explícitas de rediseño/hero y de solo auditoría mantienen su alcance. |

### Ejecutar Kit y Orbi

| Comando | Qué hace |
| --- | --- |
| [`/ask-kit`](skills/ask-kit/SKILL.md) | Pregunta qué skill te sirve. |
| [`/update-kit`](skills/update-kit/SKILL.md) | Actualiza el código fuente dedicado de upstream y vuelve a ejecutar el instalador de la suite. |
| [`/orbi`](skills/orbi/SKILL.md) | Inspecciona o gestiona de forma explícita los despliegues locales de Orbi. |
| [`/unblock`](skills/unblock/SKILL.md) | Diagnostica el trabajo bloqueado en GitHub y repara las causas autorizadas sin liberar pausas. |

Para GitHub Issues y el diagnóstico de Orbi, consulta [configuración de la entrega](docs/github-native.md).

## Interfaz de Paseo

El plugin ejecutor se eliminó. Paseo sigue siendo un host para sesiones ordinarias de
agentes de Kit. Usa GitHub y el diagnóstico de Orbi para ver el estado de la entrega; las comprobaciones históricas
del plugin no califican el nuevo sistema de entrega.

## Tu cola de trabajo

GitHub Issues es el único backlog ejecutable. Cada issue indica su resultado,
alcance, exclusiones, aceptación, verificación exacta y fuentes que lo rigen. Las dependencias
nativas de GitHub definen el orden; los epics coordinan planes más grandes sin ejecutarlos.
Los PRs fusionados, las comprobaciones, las revisiones y el historial de GitHub conservan la evidencia de la entrega.
Conserva los datos de las tareas, los intentos, los worktrees y el estado de recuperación.

Consulta [Plan Handoff](skills/shared/PLAN-HANDOFF.md). No hay un paso de admisión
al almacén de tareas de main local ni sincronización con `tasks/`.

## Seguridad antes de instalar

Cada host mantiene su propia configuración de aprobaciones y permisos; Kit no la cambia.
Lee primero [instalación](docs/installation.md) y
[desinstalación y recuperación](docs/uninstall.md). No des credenciales de producción
a los agentes desatendidos, y empieza con repositorios donde un commit local automático sea
aceptable.

## Actualización

**Suite completa:** invoca explícitamente `/update-kit` (Claude Code: `/kit:update-kit`;
Codex: `$kit:update-kit`). Mantiene el checkout completo
de `main` de upstream en `${XDG_DATA_HOME:-$HOME/.local/share}/kit/source` y
vuelve a ejecutar su instalador, incluso en la misma revisión. El alcance por defecto puede instalar
Pi-Bolt (nunca el Pi estándar) y reinicia solo las integraciones activas afectadas que estén comprobadas. Las ejecuciones repetidas sin cambios no reinician servicios.
Las solicitudes sin reinicios se rechazan antes de cualquier cambio. Consulta [seguridad, vista previa y recuperación de Update Kit](docs/installation.md#update-kit).
Después, recarga la sesión actual del agente; la instalación no es una calificación real.

**Pi-Bolt:** actualiza el paquete con
`pi-bolt update git:github.com/TrebuchetDynamics/kit`. Un Pi estándar instalado
de forma independiente puede usar `pi update git:github.com/TrebuchetDynamics/kit` en el almacén compartido.

**Claude Code y Codex:** actualiza el marketplace y el plugin a través de su CLI. Consulta
[actualizaciones multi-host](docs/cross-host.md) para ver los comandos exactos.

## Qué demuestra la verificación

| Host | Evidencia y límites |
| --- | --- |
| Pi | Instalación aislada y detección de recursos anteriores, más pruebas del paquete/comandos; el paquete actual todavía necesita una nueva calificación nativa/real. |
| Claude Code | Están registradas la validación del plugin y una instalación aislada anterior; ese registro no demuestra ningún flujo real con un modelo. |
| Codex | Instalación aislada y detección de skills anteriores, más comprobaciones del paquete portable; el paquete actual todavía necesita una nueva calificación nativa/real. |

El contenido del paquete cambió desde algunas ejecuciones de instalación aislada. El
[registro de verificación multi-host](docs/cross-host.md#behavior-and-verification) indica las
versiones probadas y las brechas; [pruebas y compatibilidad](docs/testing.md) cubre las comprobaciones específicas de cada host.
Usa la evidencia de issues/PRs de GitHub y `orbi status`/`orbi doctor` para la entrega actual.
El diagnóstico heredado de la flota queda solo para recuperación. Ningún registro ni prueba de paquete
demuestra la calidad de la salida del modelo ni la entrega en Git.

## Estado del proyecto

La evidencia sin conexión es amplia y el diseño es ambicioso, pero **la confiabilidad real
sostenida todavía no está demostrada**. Una evaluación externa (2026-10-21) calificó alto el concepto
y el valor potencial, y la confiabilidad demostrada con 5/10. Sus advertencias: no dediques
más esfuerzo a mejorar el conjunto de herramientas que a construir productos con él, y toma en serio
la configuración permisiva de los hosts.
El siguiente paso es una evaluación de 30 días en repositorios reales con permisos controlados: tareas completadas sin intervención,
regresiones, atención del propietario, costo por tarea verificada, tiempo hasta el merge y recuperación ante fallos.
Mide el nuevo ciclo a través del historial de GitHub y del diagnóstico de Orbi. Los
[requisitos de evaluación](docs/evaluation.md) no establecen que el piloto de Orbi
o la flota estén calificados.

## Documentación

| Empieza aquí | Profundiza |
| --- | --- |
| [Instalación y exclusión de políticas](docs/installation.md) | [Referencia de comandos y configuración](docs/reference.md) |
| [Incorporación y comprobaciones del primer uso](docs/onboarding.md) | [Arquitectura y alcance del producto](docs/project.md) |
| [Comandos y flujos](docs/workflows.md) | [Comportamiento multi-host y verificación](docs/cross-host.md) |
| [Estándar de skills](docs/skill-standard.md) | [Pruebas y compatibilidad](docs/testing.md) |
| [Solución de problemas](docs/troubleshooting.md) | [Desinstalación y recuperación](docs/uninstall.md) |
| [Dependencias, reproducibilidad y licencias](docs/dependencies.md) | [Valoración y evaluación de 30 días](docs/evaluation.md) |

**Ejecutar e inspeccionar:** [entrega con GitHub/Orbi](docs/github-native.md) ·
[sesiones de tmux con `tx`](tmux/README.md) · [Registro de cambios](CHANGELOG.md) ·
[Memoria y datos conservados](docs/memory.md) · [Agregar skills](docs/contributing.md)

Todas las skills usan las [reglas de redacción compartidas](skills/shared/COMMUNICATION.md): ASD-STE100
más el glosario del proyecto de destino. Los reportes indican qué cambió, qué pasó y qué
sigue pendiente; esas instrucciones no son prueba de cumplimiento total de ASD-STE100.

Licenciado bajo la [Licencia MIT](LICENSE). Los componentes de terceros incluidos conservan sus propias
licencias y atribuciones; consulta [detalles de licencias](docs/dependencies.md#licensing).
