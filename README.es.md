# Kit

[English](README.md) · **Español** · [![CI sin conexión](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml/badge.svg)](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml)

<a id="a-toolset-of-skills-for-coding-agents"></a>

**Kit añade 49 skills a Pi, Claude Code, Codex y OpenCode para trabajar en tu repositorio.**
Revisa cambios, prueba una página o convierte una idea en issues de GitHub.
Puedes usar las skills en tu sesión sin ejecutar [Orbi](#cómo-funciona).

[Instalación](#instalación) · [Primer uso](#primer-uso-en-tu-proyecto) · [Skills](#las-skills) · [Orbi](#comandos-de-orbi) · [Documentación](#documentación)

<a id="qué-necesitas"></a>

## Instalación

Elige un agente con un modelo configurado. Usa su comando de planificación para el [primer ejercicio](#primer-uso-en-tu-proyecto).

| Agente | Comando de planificación |
| --- | --- |
| [Pi](#pi) | `/plan-with-me` |
| [Claude Code](#claude-code) | `/kit:plan-with-me` |
| [Codex](#codex) | `$kit:plan-with-me` |
| [OpenCode](#opencode) | `/plan-with-me` |

> Kit conserva los permisos de tu agente. Mantén las credenciales de producción fuera de su alcance.
> La planificación puede publicar issues. Si [Orbi](https://github.com/orbi-build/orbi) está activo, por defecto puede fusionar cambios **sin aprobación humana**. [Consulta las medidas de seguridad](#seguridad-antes-de-instalar).

Ejecuta solo los comandos de tu agente. Para instalar varias herramientas, usa el [instalador completo](#todo-a-la-vez-installsh).

### Pi

```sh
pi install git:github.com/TrebuchetDynamics/kit
```

¿Te falta Pi? Ejecuta `./install.sh --only pi-bolt,pi` desde una copia local de Kit.
Kit solo instala la variante Pi-Bolt, que comparte con Pi la configuración y los paquetes de `~/.pi/agent`.
[Instalación y recuperación de Pi](docs/installation.md#pi-harness-bootstrap)

### Claude Code

```sh
claude plugin marketplace add TrebuchetDynamics/kit
claude plugin install kit@kit
```

### Codex

Usa una versión de la CLI de Codex compatible con plugins.

```sh
codex plugin marketplace add TrebuchetDynamics/kit --ref main
codex plugin add kit@kit-marketplace
```

### OpenCode

Instala las skills de Kit y los dos comandos de planificación desde una [copia local permanente de Kit](docs/cross-host.md#opencode).

```sh
python3 adapters/opencode/install.py
```

## Primer uso en tu proyecto

Abre una sesión nueva en **el repositorio de tu proyecto**. Prueba este ejemplo en Pi u OpenCode.
En Claude Code, empieza con `/kit:plan-with-me`. En Codex, empieza con `$kit:plan-with-me`.

```text
/plan-with-me questions only: haz una pregunta sobre la caché y detente
```

Deberías recibir una pregunta pertinente, **sin cambios en archivos ni issues nuevos**.
Usa `questions only` si solo quieres conversar. Por defecto, los comandos de planificación publican issues en GitHub.
[Prueba el ejercicio completo](docs/onboarding.md) o [explora las skills](#las-skills).

## Otras opciones de instalación

<a id="paseo"></a>

**Paseo** · Ejecuta Pi, Claude Code o Codex con Kit instalado en un espacio de trabajo de Paseo.

<a id="hermes-optional"></a>

Kit ya no admite Hermes. [Desinstala una versión anterior](docs/uninstall.md#earlier-hermes-installs).

<a id="todo-a-la-vez-installsh"></a>

<details>
<summary><strong>Instalación completa con <code>install.sh</code></strong> · Puede guardar cambios en un stash y reactivar temporizadores de Orbi desactivados fuera de Kit</summary>

Necesitas Git y Python 3. Primero consulta qué se instalaría.

```sh
git clone https://github.com/TrebuchetDynamics/kit && cd kit
./install.sh --dry-run
```

- **Copia local.** El instalador guarda tus cambios en un stash antes de ejecutar el pull. El stash queda guardado. Conserva el comando de recuperación que imprime. Usa `--no-pull` para omitir ambos pasos.
- **Orbi.** Usa `--skip orbi` para dejar Orbi intacto. En Linux, el instalador actualiza los despliegues verificados a la última versión de Orbi y puede reactivar temporizadores desactivados fuera de Kit. Los despliegues que detuviste con `/orbi stop` o `/orbi pause` siguen detenidos, pero una actualización completa interrumpe los workers en ejecución. El instalador omite la actualización del conjunto solo si todos los demás despliegues tienen la última versión y sus temporizadores configurados están habilitados y activos.
- **Servicios.** Los cambios pueden reiniciar las integraciones activas afectadas.

Ejecuta `./install.sh --menu` para elegir componentes o `./install.sh` para instalar los ocho.
Incluye Pi-Bolt, Kit para Pi, `tx` para tmux, el navegador Ladybird, las integraciones de Claude Code, Codex y OpenCode, y la CLI de Orbi. Omite los agentes ausentes.
[Detalles del instalador](docs/installation.md#everything-installsh-does)

</details>

<a id="solo-tx-tx-installsh"></a>

<details>
<summary><strong>Solo <code>tx</code> para tmux</strong> · Sustituye la configuración y guarda copias de seguridad</summary>

El [instalador independiente](tmux/README.md) instala `tx`, el autocompletado, la configuración de tmux y las utilidades.
Sustituye `~/.tmux.conf` y las utilidades tras guardar copias `.bak.<timestamp>`.
Desde una copia local, `./install.sh --only tx` conserva los archivos existentes.

```sh
curl -fsSL https://raw.githubusercontent.com/TrebuchetDynamics/kit/main/tx-install.sh | sh
```

Desde una copia local, usa `./tx-install.sh` o `./tx-install.sh --verbose` para ver el resultado de cada archivo.

</details>

## Cómo funciona

![Kit publica issues en GitHub. Orbi y Pi implementan y prueban los cambios y abren un PR para revisión independiente antes de la fusión.](assets/readme/workflow.svg)

1. **Planificar.** `/plan-with-me` te consulta las decisiones que requieren tu participación. `/plan-for-me` investiga dentro del alcance acordado sin entrevista.
2. **Publicar.** Kit crea cada issue con `ai-planning`, un resultado, alcance, criterios de aceptación y pruebas. Verifica las dependencias «blocked by» de GitHub y añade `ai-ready` al final. Las tareas exclusivamente humanas se marcan con `owner-task` y nunca se despachan.
3. **Entregar con Orbi (opcional).** Cada despliegue revisa un repositorio cada pocos minutos. Toma los issues por prioridad (`p0`, luego `bug` y después los demás), del más antiguo al más reciente en cada grupo. Pi y tu modelo implementan y prueban cada cambio. Orbi abre un pull request (PR) y lo fusiona tras superar la revisión independiente y las pruebas obligatorias.

<a id="your-work-queue"></a>

GitHub Issues es la única lista de tareas. Si algo falla, conserva los datos de las tareas, los intentos, los worktrees y el estado de recuperación.
Consulta el [traspaso del plan](skills/shared/PLAN-HANDOFF.md) y la [entrega con GitHub](docs/github-native.md).

## Las skills

Los ejemplos usan comandos de Pi. Sustituye la barra inicial por `/kit:` en Claude Code o por `$kit:` en Codex.

- **Elegir una skill.** [`/ask-kit`](skills/ask-kit/SKILL.md) recomienda un comando y se detiene.
- **Explorar una idea.** [`/grilling`](skills/grilling/SKILL.md) hace preguntas. [`/grill-with-docs`](skills/grill-with-docs/SKILL.md) también registra las decisiones confirmadas.
- **Revisar cambios locales.** [`/ponytail-review`](skills/ponytail-review/SKILL.md) revisa los cambios y el código que los usa.

Puedes invocar una skill directamente o desde otro flujo. Los agentes pueden cargar [`/ladybird`](skills/ladybird/SKILL.md) automáticamente cuando necesitan renderizar una página.

**Seguridad de Git** · Las [solicitudes de solo lectura](skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership) nunca hacen fetch ni sincronizan Git.
Solo `/plan-with-me` y `/plan-for-me` con permiso de escritura e invocados directamente pueden [hacer un único pull antes del análisis](skills/shared/PLANNER-FRESHNESS.md#standalone-planner-freshness).
Se exige una copia limpia y de uso exclusivo, la rama correcta, un upstream verificado y un avance fast-forward sin commits exclusivamente locales.
Los demás flujos de planificación y las solicitudes explícitas de no hacer pull o no sincronizar omiten la sincronización de Git.

<a id="skills-que-trabajan-en-tu-sesión-sin-orbi"></a>

<details>
<summary><strong>En tu sesión · entrevistas, código, Git, investigación, diseño y documentación</strong></summary>

#### Entrevistas de planificación

- [`/grilling`](skills/grilling/SKILL.md) Pone a prueba una idea en rondas, con una recomendación por pregunta.
- [`/grill-with-docs`](skills/grill-with-docs/SKILL.md) Registra las decisiones confirmadas en documentos de decisiones de arquitectura y en el glosario.

#### Construir y Git en esta sesión

- [`/100x`](skills/100x/SKILL.md) Crea y revisa un prototipo con la CLI 100x (0.1.1), que se instala por separado.
- [`/goal`](skills/goal/SKILL.md) Sigue un objetivo y verifica cada criterio de finalización.
- [`/lgtm`](skills/lgtm/SKILL.md) Acepta la última recomendación y continúa.
- [`/git-commit-push`](skills/git-commit-push/SKILL.md) Guarda, sincroniza y publica la rama actual en su upstream verificado. `pull`, `sync` o `merge` solo integran. `all` incluye los worktrees terminados.
- [`/push`](skills/push/SKILL.md) Guarda, fusiona y envía todas las ramas y worktrees a `main`; `/push here` solo entrega esta copia.
- [`/apk-get`](skills/apk-get/SKILL.md) Encuentra la app, compila un APK de release ARM64 y lo sube con `s3upload`.
- [`/playstore-listing`](skills/playstore-listing/SKILL.md) Prepara textos e imágenes para todos los idiomas de la ficha de Google Play. Solo publica si se pide expresamente.
- [`/autonomous-codebase-improver`](skills/autonomous-codebase-improver/SKILL.md) Mejora el repositorio con cambios pequeños y revisión independiente.
- [`/split-folder`](skills/split-folder/SKILL.md) Reorganiza una carpeta sin cambiar el comportamiento.

#### Mantenlo simple (Ponytail)

- [`/ponytail`](skills/ponytail/SKILL.md) Elige un nivel de simplicidad para esta conversación.
- [`/ponytail-review`](skills/ponytail-review/SKILL.md) Revisa un cambio y el código con el que se conecta.
- [`/ponytail-gain`](skills/ponytail-gain/SKILL.md) Muestra los resultados de benchmarks de Ponytail de upstream.
- [`/ponytail-help`](skills/ponytail-help/SKILL.md) Explica los comandos de Ponytail incluidos.

#### Investigación y el navegador

- [`/wigolo`](skills/wigolo/SKILL.md) Busca en la web con Wigolo y cita fuentes verificadas.
- [`/heurisma`](skills/heurisma/SKILL.md) Contrasta una hipótesis con fuentes y evidencia en contra.
- [`/ladybird`](skills/ladybird/SKILL.md) Lee, captura o controla una página con Ladybird headless. `./install.sh` instala el navegador.
- [`/responsive-screenshots`](skills/responsive-screenshots/SKILL.md) Captura páginas en distintos breakpoints y reporta desbordamientos.

#### Diseño de UI

- [`/forever-components`](skills/forever-components/SKILL.md) Busca componentes de Forever y adapta el código elegido a tu proyecto.
- [`/ui-ux-pro-max`](skills/ui-ux-pro-max/SKILL.md) Consulta [paletas, fuentes y guías de diseño](docs/workflows.md#visual-reference-workflows) sin conexión.
- [`/brand-identity`](skills/brand-identity/SKILL.md) Compara direcciones de marca y exporta el kit de marca seleccionado.

#### Movimiento, 3D, arte y juegos

- [`/genjutsu`](skills/genjutsu/SKILL.md) Diseña el movimiento de las interacciones con el stack existente del proyecto.
- [`/motion-graphics`](skills/motion-graphics/SKILL.md) Construye líneas de tiempo y [verifica los fotogramas renderizados mediante búsqueda](docs/workflows.md#motion-workflows).
- [`/open-3d`](skills/open-3d/SKILL.md) Construye escenas 3D procedurales para el navegador, comprueba los viewports y captura video verificado.
- [`/procedural-drawing`](skills/procedural-drawing/SKILL.md) Dibuja ilustraciones renderizadas por CPU a partir de un estilo seleccionado.
- [`/genart`](skills/genart/SKILL.md) Crea arte generativo con semilla y [comprueba la repetibilidad de Canvas en local](skills/genart/canvas.md). La verificación de SVG es manual.
- [`/sakurai`](skills/sakurai/SKILL.md) Revisa un juego con las referencias en japonés de Sakurai en línea. Redistribuirlas requiere permiso.

#### Documentación e instrucciones para agentes

- [`/docs-sync`](skills/docs-sync/SKILL.md) Actualiza la documentación y concilia los issues con el código. Usa `docs` para limitar los cambios a la documentación.
- [`/agents-md-generator`](skills/agents-md-generator/SKILL.md) [Reescribe](docs/workflows.md#repository-instruction-reconciliation) `AGENTS.md` y `CLAUDE.md` por defecto. Usa `audit` para un análisis de solo lectura. Claude Code usa `/kit:agents-md-generator` y Codex usa `$kit:agents-md-generator`.
- [`/writing-for-agents`](skills/writing-for-agents/SKILL.md) Mejora la redacción y la estructura de las skills y de la documentación para agentes.

#### Kit en sí

- [`/ask-kit`](skills/ask-kit/SKILL.md) Pregunta qué skill te sirve.
- [`/update-kit`](skills/update-kit/SKILL.md) Actualiza el código fuente dedicado de upstream y vuelve a ejecutar el instalador de la suite.

</details>

<a id="skills-que-publican-issues-para-orbi"></a>

<details>
<summary><strong>Planificación y auditorías · publican issues en GitHub por defecto</strong></summary>

Estos comandos publican los issues aptos con `ai-ready` para Orbi. Las peticiones de edición, corrección o solo lectura respetan los límites de cada skill.

- [`/plan-with-me`](skills/plan-with-me/SKILL.md) Aclara los requisitos contigo y publica issues.
- [`/plan-for-me`](skills/plan-for-me/SKILL.md) Investiga y publica issues sin entrevista.
- [`/grill-me`](skills/plan-with-me/SKILL.md) Alias de Pi para cuestionar un plan. Usa `/kit:plan-with-me challenge this plan` en Claude Code o `$kit:plan-with-me challenge this plan` en Codex.
- [`/repomix`](skills/repomix/SKILL.md) Revisa el repositorio y publica correcciones verificadas. Usa `map`, `scope`, `impact` o `report` para el análisis local.
- [`/bug-harvest`](skills/bug-harvest/SKILL.md) Verifica posibles errores uno por uno.
- [`/state-machine`](skills/state-machine/SKILL.md) Detecta transiciones inseguras. En Pi usa `/skill:state-machine`. [Otros agentes](docs/workflows.md#state-machine)
- [`/test-optimizer`](skills/test-optimizer/SKILL.md) Identifica pruebas redundantes que no aportan protección.
- [`/unused-code`](skills/unused-code/SKILL.md) Publica issues para retirar código inaccesible verificado. Solo lo elimina si lo pides explícitamente.
- [`/improve-codebase-architecture`](skills/improve-codebase-architecture/SKILL.md) Detecta límites deficientes entre módulos y verifica las correcciones solicitadas.
- [`/ponytail-audit`](skills/ponytail-audit/SKILL.md) Audita un repositorio o una carpeta.
- [`/ponytail-debt`](skills/ponytail-debt/SKILL.md) Detecta cuándo toca revisar un atajo. Usa `no-write` para obtener solo un informe.
- [`/impeccable`](skills/impeccable/SKILL.md) [Publica issues detallados de interfaz](docs/workflows.md#ui-findings) para cualquier petición de UI; `apply` autoriza la edición. Opción predeterminada para interfaces. Prueba `/impeccable review the checkout flow on mobile`.
- [`/game-review`](skills/game-review/SKILL.md) Revisa la jugabilidad y los controles con pruebas de juego. Usa `report only` para evitar la publicación.
- [`/beautify-github-readme`](skills/beautify-github-readme/SKILL.md) Audita el README. Pide la edición expresamente o usa `audit only` para evitar la publicación.
- [`/autoresearch`](skills/autoresearch/SKILL.md) Realiza experimentos y publica hallazgos que justifican cambios. Usa `read-only` para ver los resultados en el chat.

</details>

<a id="orbi-entregar-y-recuperar"></a>

<details>
<summary><strong>Gestionar Orbi y recuperar trabajo bloqueado</strong></summary>

- [`/orbi`](skills/orbi/SKILL.md) Consulta los despliegues o gestiónalos de forma explícita. `/orbi now` procesa los issues listos en esta sesión.
- [`/unblock`](skills/unblock/SKILL.md) Resuelve decisiones delegadas, corrige PRs bloqueados y fusiona los que cumplen los requisitos. `/unblock read-only` solo consulta.

</details>

## Comandos de Orbi

La entrega automática requiere Linux con systemd, una sesión abierta en la CLI de GitHub (`gh`), `uv` y un proveedor de modelos para Pi. Cada tarea consume tokens. macOS admite los comandos de solo lectura salvo los eventos del registro de Linux.

Consulta el estado con `/orbi` en Pi, `/kit:orbi` en Claude Code o `$kit:orbi` en Codex.
Lee la [guía de despliegue](docs/github-native.md) antes de ejecutar `/orbi setup`, que inicia la entrega.

<details>
<summary><strong>Comandos y opciones de recuperación de Orbi</strong></summary>

| Comando | Qué hace |
| --- | --- |
| `/orbi` o `/orbi status` | Muestra los slots, el issue actual y la cola de cada despliegue. No cambia nada. |
| `/orbi explain 47` o `/orbi history 47` | Explica si Orbi puede tomar o reanudar el issue, o muestra los intentos previos. |
| `/orbi config` o `/orbi health` | Muestra la configuración y sus fuentes o revisa los requisitos y el despliegue. |
| `/orbi workers` o `/orbi events` | Muestra los procesos locales o los eventos recientes del registro de Linux. |
| `/orbi insights --dry-run` | Cuenta las evaluaciones en caché sin ejecutar un modelo ni modificar la caché. |
| `/orbi setup` | Prepara un despliegue para este repositorio y lo inicia. |
| `/orbi update` | Actualiza el despliegue a la versión más reciente de Orbi y lo inicia. |
| `/orbi pause` | Pausa la planificación de este despliegue sin esperar a que terminen los workers. Un worker que ya esté arrancando puede tomar una incidencia. |
| `/orbi resume` | Reactiva la planificación sin interrumpir los workers ni actualizar el motor. |
| `/orbi stop` | Detiene la planificación y los workers en ejecución. |
| `/orbi now` | Esta sesión trabaja los issues listos uno por uno y entrega cada PR a Orbi para la revisión y el merge. Si no hay ninguno listo, desbloquea los issues retenidos y repara los PR de Orbi atascados. `--max N` pone un límite; `#N` hace un solo issue; `fix #P` repara un solo PR. Usa `--dry-run` para simular o `/orbi now help` para ver las opciones. |
| `/orbi help` | Lista cada acción y sus límites. No cambia nada. |

Cada acción, opción y camino de recuperación está en
[uso de Orbi](docs/github-native.md#using-orbi) y en la
[referencia del ciclo de vida](skills/orbi/references/lifecycle.md).

</details>

<a id="paseo-interface"></a>

## Seguridad antes de instalar

- **Orbi fusiona automáticamente** tras la CI obligatoria y una revisión independiente con IA. Para exigir [aprobación humana](docs/github-native.md#human-acceptance-is-a-separate-gate), configura `human_review_gate = true` antes de activar Orbi.
  Mantén activas la protección de ramas y la CI obligatoria.
- **Empieza en pequeño.** Prueba Orbi primero en un repositorio donde un mal merge
  cueste poco.
- **No des credenciales de producción a los agentes.** Un agente puede usar cualquier
  credencial que pueda leer.
- **Revisa los permisos del agente.** Cada agente conserva sus reglas de aprobación.

Lee la [instalación](docs/installation.md) y la [desinstalación y recuperación](docs/uninstall.md).

## Actualización

- **Instalación completa** · `/update-kit` (Claude Code: `/kit:update-kit`; Codex: `$kit:update-kit`),
  o vuelve a ejecutar `./install.sh` desde tu checkout. Consulta la
  [seguridad de la actualización](docs/installation.md#update-kit).
- **Pi-Bolt o Pi** · `pi-bolt update git:github.com/TrebuchetDynamics/kit`, o
  `pi update git:github.com/TrebuchetDynamics/kit`.
- **Claude Code, Codex y OpenCode** · Consulta las [actualizaciones por host](docs/cross-host.md).

La actualización completa puede reiniciar servicios. Usa `/update-kit --skip orbi` para excluir Orbi. Abre una sesión nueva después de actualizar.

## Estado del proyecto

**La fiabilidad sostenida sigue sin demostrarse.** El [plan de evaluación de 30 días](docs/evaluation.md) mide tareas completadas sin ayuda, regresiones, tiempo del responsable, coste por tarea y tiempo hasta el merge.

<a id="what-verification-proves"></a>

Las pruebas sin conexión cubren el empaquetado y el comportamiento. La calidad de las respuestas del modelo se evalúa por separado.
El [registro de verificación](docs/cross-host.md#behavior-and-verification) detalla las instalaciones en entornos aislados, las versiones y las comprobaciones pendientes.

## Documentación

| Empieza aquí | Profundiza |
| --- | --- |
| [Instalación](docs/installation.md) | [Referencia de comandos y configuración](docs/reference.md) |
| [Incorporación](docs/onboarding.md) | [Arquitectura y alcance](docs/project.md) |
| [Comandos y flujos de trabajo](docs/workflows.md) | [Comportamiento entre hosts](docs/cross-host.md) |
| [Entrega con GitHub y Orbi](docs/github-native.md) | [Pruebas](docs/testing.md) |
| [Solución de problemas](docs/troubleshooting.md) | [Desinstalación y recuperación](docs/uninstall.md) |
| [Glosario](docs/GLOSSARY.md) | [Dependencias y licencias](docs/dependencies.md) |

[sesiones de tmux con `tx`](tmux/README.md) · [Changelog](CHANGELOG.md) ·
[Datos conservados](docs/memory.md) · [Añadir skills](docs/contributing.md) ·
[Estándar de skills](docs/skill-standard.md)

Las skills escriben en [inglés técnico simplificado ASD-STE100](skills/shared/COMMUNICATION.md)
más el glosario de tu proyecto.

Publicado bajo la [licencia MIT](LICENSE). Los componentes de terceros incluidos
conservan sus propias licencias; consulta las [licencias](docs/dependencies.md#licensing).
