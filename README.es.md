# Kit

[English](README.md) · **Español**

[![CI sin conexión](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml/badge.svg)](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml)

<a id="a-toolset-of-skills-for-coding-agents"></a>

**Kit es un conjunto de 49 skills para agentes de programación.** Funciona en **Pi**,
**Claude Code** y **Codex**. Escribes un comando, como `/plan-with-me`, y el agente
sigue los pasos y límites de esa skill.

La mayoría de las skills hacen su trabajo en tu sesión: revisan código, escriben
documentación, prueban páginas en un navegador sin interfaz, diseñan UI y más. Las
skills de planificación y auditoría convierten una idea o un hallazgo en **GitHub
Issues** completos, cada uno con resultado, alcance, criterios de aceptación y
comprobaciones.

**[Orbi](https://github.com/orbi-build/orbi)** es un proyecto aparte y opcional que
entrega esos issues. Se ejecuta en tu máquina Linux y revisa GitHub cada pocos
minutos. Elige los issues `ai-ready` elegibles por prioridad (`p0`, luego `bug` y
después los demás), del más antiguo al más reciente en cada grupo. Usa Pi y tu modelo para escribir y
probar el código, y abre un PR. Una revisión aparte comprueba el PR, y Orbi lo
fusiona cuando pasa la CI. **Por defecto, ninguna persona aprueba el merge.** Lee
la [seguridad](#seguridad-antes-de-instalar) antes de dejar que Orbi trabaje en un repositorio.

![Kit planifica GitHub Issues; Orbi y Pi implementan, prueban, abren un PR, revisan y fusionan](assets/readme/workflow.svg)

[Instalación](#instalación) · [Primer uso](#primer-uso-en-tu-proyecto) ·
[Cómo funciona](#cómo-funciona) · [Skills](#las-skills) · [Orbi](#comandos-de-orbi) ·
[Seguridad](#seguridad-antes-de-instalar) · [Documentación](#documentación)

## Qué necesitas

- **Para las skills:** Pi, Claude Code o Codex, con un modelo ya configurado.
  OpenCode recibe los dos comandos de planificación.
- **Para `install.sh`:** Git y Python 3.
- **Para Orbi:** Linux con systemd, la CLI de GitHub (`gh`) con sesión iniciada, `uv`
  y un proveedor de modelos que Pi pueda usar. Cada tarea de Orbi cuesta tokens del
  modelo. En macOS, Orbi solo muestra el estado.

## Instalación

Instala Kit en el agente que usas. Después abre una sesión nueva para que el agente
encuentre las skills.

### Pi

Si instalaste Pi por tu cuenta:

```sh
pi install git:github.com/TrebuchetDynamics/kit
```

Pi-Bolt es el único arnés de Pi que instala Kit. Pi-Bolt es una compilación nativa de
Pi que lee la misma configuración y los mismos paquetes de `~/.pi/agent`, así que una
sola instalación de Kit sirve para ambos. Desde un checkout de Kit,
`./install.sh --only pi-bolt,pi` instala Pi-Bolt y después Kit. Consulta la
[instalación de Pi y su recuperación](docs/installation.md#pi-harness-bootstrap).

### Claude Code

```sh
claude plugin marketplace add TrebuchetDynamics/kit
claude plugin install kit@kit
```

### Codex

Necesita una CLI de Codex con soporte para plugins:

```sh
codex plugin marketplace add TrebuchetDynamics/kit --ref main
codex plugin add kit@kit-marketplace
```

### OpenCode

Desde un checkout de Kit, ejecuta `python3 adapters/opencode/install.py` una vez.
Consulta la [configuración de OpenCode](docs/cross-host.md#opencode).

### Paseo

Instala Kit en Pi, Claude Code o Codex como se indica arriba y ejecuta ese agente en
un espacio de trabajo de Paseo.

<a id="hermes-optional"></a>

Kit ya no es compatible con Hermes. Para quitar una instalación anterior de Hermes,
consulta la [desinstalación](docs/uninstall.md#earlier-hermes-installs).

### Todo a la vez: `install.sh`

```sh
git clone https://github.com/TrebuchetDynamics/kit && cd kit
./install.sh --dry-run    # muestra lo que haría
./install.sh              # instala todo lo disponible
./install.sh --menu       # elige componentes
```

Por defecto, `install.sh` instala o actualiza siete componentes: Pi-Bolt, el paquete
de Kit para Pi, `tx` (un lanzador de tmux), Ladybird (un navegador sin interfaz), los
plugins de Claude Code y Codex, y la CLI de Orbi. Si falta un host, lo omite. Ten en
cuenta dos efectos antes de la primera ejecución:

- **Primero actualiza este checkout.** Guarda tus cambios sin confirmar en un stash
  de Git e imprime el comando para recuperarlos. Nunca borra el stash. Usa
  `--no-pull` para omitir este paso.
- **Actualiza tus despliegues de Orbi.** En Linux actualiza cada despliegue de Orbi a
  la versión más reciente y vuelve a iniciar su planificación, aunque sus timers
  estuvieran en pausa. Un despliegue que detuviste con `/orbi stop` sigue detenido, y
  si todos los despliegues ya están al día, no cambia nada. Usa
  `--skip orbi` para no tocar Orbi.

Consulta [todo lo que hace `install.sh`](docs/installation.md#everything-installsh-does).

## Primer uso en tu proyecto

Abre **tu proyecto**, no este checkout, y haz una pregunta de planificación:

```text
/plan-with-me questions only: help me clarify a caching improvement; ask one question, then stop
```

En Claude Code escribe `/kit:plan-with-me`, y en Codex `$kit:plan-with-me`. Deberías
recibir una pregunta pertinente y ningún cambio en los archivos. ¿No sabes qué skill
usar? Pregunta a `/ask-kit`. Después prueba el
[ejercicio completo de incorporación](docs/onboarding.md).

## Cómo funciona

1. **Planificar.** `/plan-with-me` te pregunta qué quieres. `/plan-for-me` investiga y
   decide por ti, dentro del alcance que aceptas. Ambos publican GitHub Issues.
2. **Publicar.** Cada issue se crea primero como `ai-planning`. Kit enlaza las
   dependencias (el "blocked by" nativo de GitHub), comprueba el issue y añade
   `ai-ready` al final. El trabajo que solo puede hacer una persona recibe
   `owner-task` y nunca se despacha.
3. **Entregar.** Orbi toma los issues `ai-ready` uno a uno: implementa, prueba, abre
   el PR, revisa y fusiona. Un despliegue de Orbi sirve a un repositorio. Para hacer
   issues en tu propia sesión, usa `/orbi now`: toma los issues listos uno a uno.
4. **Observar.** Los issues y PRs de GitHub son el registro. `/orbi status` muestra
   qué hace cada despliegue.
5. **Recuperar.** `/unblock` toma las decisiones delegadas, corrige los PRs
   bloqueados y fusiona los que cumplen los requisitos. Usa `/unblock read-only`
   para revisar sin hacer cambios.

<a id="your-work-queue"></a>

Los GitHub Issues son el único backlog. Kit y Orbi no guardan otra lista de tareas.
Conserva los datos de las tareas, los intentos, los worktrees y el estado de
recuperación: Kit nunca los borra para eliminar un fallo. Consulta el
[traspaso del plan](skills/shared/PLAN-HANDOFF.md) y la
[entrega nativa de GitHub](docs/github-native.md).

## Las skills

Ejecutas una skill escribiendo su comando, o un flujo te la pasa. La única
excepción es [`/ladybird`](skills/ladybird/SKILL.md): los agentes la cargan por su cuenta cuando una tarea necesita una
página renderizada. Cada skill indica sus propios límites y qué significa "terminado". ¿No sabes
cuál te sirve? Pregunta a [`/ask-kit`](skills/ask-kit/SKILL.md).

Todas las skills usan el [contrato de frescura según el modo](skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership).
Las solicitudes de solo lectura, incluido el ejemplo de solo preguntas de arriba,
no hacen `fetch` ni sincronizan Git. Solo los modos independientes y con permiso
de escritura de **Plan With Me** y **Plan For Me** pueden hacer `fetch` y adelantar
la rama local con un único [pull limitado a fast-forward antes de analizar el código](skills/shared/COMMON-CONTRACT.md#standalone-planner-freshness).
Esto exige un checkout limpio y de uso exclusivo en la rama prevista, un upstream
configurado y verificado, y que no haya commits exclusivos de la rama local. Las
solicitudes explícitas de no hacer `pull` o no sincronizar y las demás vías de
planificación no hacen `fetch` ni sincronizan Git.

### Orbi: entregar y recuperar

Ejecuta y repara los despliegues de Orbi de esta máquina, o trabaja la cola de Orbi
desde esta sesión.

| Comando | Qué hace |
| --- | --- |
| [`/orbi`](skills/orbi/SKILL.md) | Inspecciona o gestiona de forma explícita los despliegues locales de Orbi. `/orbi now` trabaja la cola lista desde esta sesión y entrega cada PR a Orbi. |
| [`/unblock`](skills/unblock/SKILL.md) | Resuelve decisiones en los issues, corrige PRs y los fusiona cuando se cumplen las reglas de responsabilidad y revisión. |

Para GitHub Issues y el diagnóstico de Orbi, consulta [configuración de la entrega](docs/github-native.md).

### Skills que publican issues para Orbi

Por defecto, estas skills publican GitHub Issues completos con la etiqueta `ai-ready`;
Orbi, o `/orbi now` en tu sesión, los entrega. Las peticiones explícitas de edición,
corrección o sin escritura mantienen el alcance que describe cada skill.

| Comando | Qué hace |
| --- | --- |
| [`/plan-with-me`](skills/plan-with-me/SKILL.md) | Aclara la intención en conjunto y luego publica GitHub Issues completos. |
| [`/plan-for-me`](skills/plan-for-me/SKILL.md) | Investiga y publica GitHub Issues completos sin entrevista. |
| [`/grill-me`](skills/plan-with-me/SKILL.md) | Cuestiona un plan existente. Pi conserva este alias por compatibilidad. En Claude Code, usa `/kit:plan-with-me challenge this plan`. En Codex, usa `$kit:plan-with-me challenge this plan`. |
| [`/repomix`](skills/repomix/SKILL.md) | Mapea la arquitectura, empaqueta una ruta, rastrea llamadas o revisa el repositorio. Por defecto publica correcciones verificadas como issues de GitHub. |
| [`/bug-harvest`](skills/bug-harvest/SKILL.md) | Busca defectos respaldados por evidencia, un candidato a la vez. |
| [`/state-machine`](skills/state-machine/SKILL.md) | Mapea transiciones inseguras y publica los issues justificados. Pi: `/skill:state-machine`; consulta [otros hosts y uso](docs/workflows.md#state-machine). |
| [`/test-optimizer`](skills/test-optimizer/SKILL.md) | Publica reducciones justificadas de la suite como issues de GitHub. |
| [`/unused-code`](skills/unused-code/SKILL.md) | Elimina código cuya inaccesibilidad está demostrada. |
| [`/improve-codebase-architecture`](skills/improve-codebase-architecture/SKILL.md) | Expone desperdicio y bugs; verifica las correcciones pedidas explícitamente. |
| [`/ponytail-audit`](skills/ponytail-audit/SKILL.md) | Audita un repositorio o una carpeta. |
| [`/ponytail-debt`](skills/ponytail-debt/SKILL.md) | Comprueba los disparadores de revisión y publica los issues elegibles de deuda por atajos; con no-write explícito, solo reporta. |
| [`/impeccable`](skills/impeccable/SKILL.md) | [Publica hallazgos de UI accionables](docs/workflows.md#ui-findings) como issues de GitHub con alcance definido; las solicitudes explícitas de diseño/edición mantienen sus playbooks. Es la opción por defecto para trabajo de UI sin nombre. Prueba `/impeccable review the checkout flow on mobile`. |
| [`/game-review`](skills/game-review/SKILL.md) | Revisa el ciclo principal, los controles y los primeros minutos. Publica los cambios justificados como issues de GitHub para Orbi con pruebas de juego. Usa `report only` para recibir la revisión sin guardar cambios. |
| [`/beautify-github-readme`](skills/beautify-github-readme/SKILL.md) | Audita las rutas de lectura y publica issues verificados; las solicitudes explícitas de rediseño/hero y de solo auditoría mantienen su alcance. |

### Skills que trabajan en tu sesión (sin Orbi)

Estas skills hacen su trabajo en la sesión actual. No necesitan un despliegue de Orbi.

#### Entrevistas de planificación

| Comando | Qué hace |
| --- | --- |
| [`/grilling`](skills/grilling/SKILL.md) | Pone a prueba una idea en rondas, con una recomendación por pregunta. |
| [`/grill-with-docs`](skills/grill-with-docs/SKILL.md) | La misma entrevista, y registra lo que se decide como ADRs y términos del glosario. |

#### Construir y Git en esta sesión

| Comando | Qué hace |
| --- | --- |
| [`/100x`](skills/100x/SKILL.md) | Construye y revisa un prototipo en esta sesión con la CLI 100x instalada por separado (0.1.1). |
| [`/goal`](skills/goal/SKILL.md) | Mantiene vivo un objetivo hasta que la evidencia demuestre que está terminado. |
| [`/lgtm`](skills/lgtm/SKILL.md) | Acepta la última recomendación y continúa. |
| [`/git-commit-push`](skills/git-commit-push/SKILL.md) | Hace commit de la rama actual, sincroniza y hace push a su upstream verificado. `pull`/`sync`/`merge` solo integra, y `all` explícito recorre los worktrees terminados. |
| [`/push`](skills/push/SKILL.md) | Guarda los cambios elegibles solo en el checkout desde donde se invoca, hace pull de `main` verificado y entrega a `main`. |
| [`/apk-get`](skills/apk-get/SKILL.md) | Encuentra la app, compila un APK de release ARM64 y lo sube con `s3upload`. |
| [`/playstore-listing`](skills/playstore-listing/SKILL.md) | Prepara textos e imágenes para todos los idiomas de la ficha de Google Play. Solo publica si se pide expresamente. |
| [`/autonomous-codebase-improver`](skills/autonomous-codebase-improver/SKILL.md) | Trabaja varias líneas de mejora en una sola campaña. |
| [`/split-folder`](skills/split-folder/SKILL.md) | Reorganiza una carpeta sin cambiar el comportamiento. |

#### Mantenlo simple (Ponytail)

| Comando | Qué hace |
| --- | --- |
| [`/ponytail`](skills/ponytail/SKILL.md) | Elige un nivel de simplicidad. |
| [`/ponytail-review`](skills/ponytail-review/SKILL.md) | Revisa un cambio y el código con el que se conecta. |
| [`/ponytail-gain`](skills/ponytail-gain/SKILL.md) | Muestra los resultados de benchmarks de Ponytail de upstream. |
| [`/ponytail-help`](skills/ponytail-help/SKILL.md) | Explica los comandos de Ponytail incluidos. |

#### Investigación y el navegador

| Comando | Qué hace |
| --- | --- |
| [`/autoresearch`](skills/autoresearch/SKILL.md) | Investigación acotada o un ciclo de experimentos medidos. |
| [`/wigolo`](skills/wigolo/SKILL.md) | Busca en la web con Wigolo y cita fuentes verificadas. |
| [`/heurisma`](skills/heurisma/SKILL.md) | Investiga una pregunta con el método científico: hipótesis falsables, análisis reproducible, una revisión «Reviewer #2» y un informe tipo working paper. |
| [`/ladybird`](skills/ladybird/SKILL.md) | Lee, captura o controla una página con Ladybird headless. `./install.sh` instala el navegador. |
| [`/responsive-screenshots`](skills/responsive-screenshots/SKILL.md) | Captura páginas en distintos breakpoints y reporta desbordamientos. |

#### Diseño de UI

| Comando | Qué hace |
| --- | --- |
| [`/forever-components`](skills/forever-components/SKILL.md) | Preselecciona de forma explícita componentes de Forever y adapta las fuentes fijadas seleccionadas a las restricciones de diseño de tu proyecto. |
| [`/ui-ux-pro-max`](skills/ui-ux-pro-max/SKILL.md) | Sistemas de diseño y tokens: busca en una base de datos de UI/UX sin conexión estilos, paletas, fuentes y guías por stack. Consulta [flujos de referencia visual](docs/workflows.md#visual-reference-workflows). |
| [`/brand-identity`](skills/brand-identity/SKILL.md) | Compara direcciones de marca y exporta el kit de marca seleccionado. |

#### Movimiento, 3D, arte y juegos

| Comando | Qué hace |
| --- | --- |
| [`/genjutsu`](skills/genjutsu/SKILL.md) | Diseña el movimiento de las interacciones con el stack existente del proyecto. |
| [`/motion-graphics`](skills/motion-graphics/SKILL.md) | Construye líneas de tiempo y [verifica los fotogramas renderizados mediante búsqueda](docs/workflows.md#motion-workflows). |
| [`/open-3d`](skills/open-3d/SKILL.md) | Construye escenas 3D procedurales para el navegador, comprueba los viewports y captura video verificado. |
| [`/procedural-drawing`](skills/procedural-drawing/SKILL.md) | Dibuja ilustraciones renderizadas por CPU a partir de un estilo seleccionado. |
| [`/genart`](skills/genart/SKILL.md) | Crea arte generativo con semilla y [comprueba la repetibilidad de Canvas en local](skills/genart/canvas.md). La verificación de SVG es manual. |
| [`/sakurai`](skills/sakurai/SKILL.md) | Revisa un juego con la guía de Sakurai: relaciona el síntoma con las referencias de categorías en japonés en línea y da hallazgos priorizados con evidencia; el texto de upstream no se incluye sin un permiso de redistribución. |

#### Documentación e instrucciones para agentes

| Comando | Qué hace |
| --- | --- |
| [`/docs-sync`](skills/docs-sync/SKILL.md) | Mantiene la documentación y los traspasos en issues de GitHub a partir del código fuente actual. |
| [`/agents-md-generator`](skills/agents-md-generator/SKILL.md) | [Renueva ambas instrucciones raíz, audita o actualiza reglas con alcance](docs/workflows.md#repository-instruction-reconciliation). La invocación en Pi sin argumentos reescribe `AGENTS.md` y `CLAUDE.md`; `audit` es de solo lectura. Claude Code: `/kit:agents-md-generator`; Codex: `$kit:agents-md-generator`. |
| [`/writing-for-agents`](skills/writing-for-agents/SKILL.md) | Mejora la redacción y la estructura de las skills y de la documentación para agentes. |

#### Kit en sí

| Comando | Qué hace |
| --- | --- |
| [`/ask-kit`](skills/ask-kit/SKILL.md) | Pregunta qué skill te sirve. |
| [`/update-kit`](skills/update-kit/SKILL.md) | Actualiza el código fuente dedicado de upstream y vuelve a ejecutar el instalador de la suite. |

## Comandos de Orbi

Usa `/orbi` en Pi, `/kit:orbi` en Claude Code o `$kit:orbi` en Codex.

| Comando | Qué hace |
| --- | --- |
| `/orbi` o `/orbi status` | Muestra los slots, el issue actual y la cola de cada despliegue. No cambia nada. |
| `/orbi setup` | Prepara un despliegue para este repositorio y lo inicia. |
| `/orbi update` | Actualiza el despliegue a la versión más reciente de Orbi y lo inicia. |
| `/orbi stop` | Detiene la planificación y los workers en ejecución. |
| `/orbi now` | Esta sesión trabaja los issues listos uno por uno y entrega cada PR a Orbi para la revisión y el merge. Si no hay ninguno listo, desbloquea los issues retenidos y repara los PR de Orbi atascados. `--max N` pone un límite; `#N` hace un solo issue; `fix #P` repara un solo PR. |
| `/orbi help` | Lista cada acción y sus límites. No cambia nada. |

Cada acción, opción y camino de recuperación está en
[uso de Orbi](docs/github-native.md#using-orbi) y en la
[referencia del ciclo de vida](skills/orbi/references/lifecycle.md).

<a id="paseo-interface"></a>

## Seguridad antes de instalar

- **Por defecto, Orbi fusiona sin una persona.** La CI obligatoria y una revisión
  independiente con IA siguen aplicándose, pero ninguna persona aprueba el merge.
  Para exigirla, usa `human_review_gate = true`; consulta la
  [aceptación humana](docs/github-native.md#human-acceptance-is-a-separate-gate).
  Mantén activas la protección de ramas y la CI obligatoria.
- **Empieza en pequeño.** Prueba Orbi primero en un repositorio donde un mal merge
  cueste poco.
- **No des credenciales de producción a los agentes.** Un agente puede usar cualquier
  credencial que pueda leer.
- **Kit no cambia los permisos de tu agente.** Cada host conserva su propia
  configuración de aprobaciones.

Lee la [instalación](docs/installation.md) y la [desinstalación y recuperación](docs/uninstall.md).

## Actualización

- **Todo:** `/update-kit` (Claude Code: `/kit:update-kit`; Codex: `$kit:update-kit`),
  o vuelve a ejecutar `./install.sh` desde tu checkout. Consulta la
  [seguridad de la actualización](docs/installation.md#update-kit).
- **Pi-Bolt o Pi:** `pi-bolt update git:github.com/TrebuchetDynamics/kit`, o
  `pi update git:github.com/TrebuchetDynamics/kit`.
- **Claude Code y Codex:** consulta las [actualizaciones por host](docs/cross-host.md).

Abre una sesión nueva del agente después de actualizar.

## Estado del proyecto

Kit y Orbi se usan a diario en repositorios reales, y la batería de pruebas sin
conexión es grande. Pero **la fiabilidad sostenida aún no está demostrada**. Una
revisión externa (2026-10-21) valoró mucho la idea y puso un 5/10 a su fiabilidad
demostrada. El siguiente paso es una [evaluación](docs/evaluation.md) de 30 días en
repositorios reales: tareas hechas sin ayuda, regresiones, tiempo del responsable,
coste por tarea y tiempo hasta el merge.

<a id="what-verification-proves"></a>

Las pruebas demuestran el empaquetado y el comportamiento sin conexión, no la calidad
de lo que produce el modelo. La instalación en cada host se comprobó por última vez en
un directorio personal aislado; consulta el
[registro de verificación](docs/cross-host.md#behavior-and-verification) con versiones y carencias.

## Documentación

| Empieza aquí | Profundiza |
| --- | --- |
| [Instalación](docs/installation.md) | [Referencia de comandos y configuración](docs/reference.md) |
| [Incorporación](docs/onboarding.md) | [Arquitectura y alcance](docs/project.md) |
| [Comandos y flujos de trabajo](docs/workflows.md) | [Comportamiento entre hosts](docs/cross-host.md) |
| [Entrega con GitHub y Orbi](docs/github-native.md) | [Pruebas](docs/testing.md) |
| [Solución de problemas](docs/troubleshooting.md) | [Desinstalación y recuperación](docs/uninstall.md) |
| [Glosario](docs/GLOSSARY.md) | [Dependencias y licencias](docs/dependencies.md) |

También: [sesiones de tmux con `tx`](tmux/README.md) · [Changelog](CHANGELOG.md) ·
[Datos conservados](docs/memory.md) · [Añadir skills](docs/contributing.md) ·
[Estándar de skills](docs/skill-standard.md)

Las skills escriben en [inglés técnico simplificado ASD-STE100](skills/shared/COMMUNICATION.md)
más el glosario de tu proyecto.

Publicado bajo la [licencia MIT](LICENSE). Los componentes de terceros incluidos
conservan sus propias licencias; consulta las [licencias](docs/dependencies.md#licensing).
