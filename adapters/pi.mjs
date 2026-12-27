import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const skillsRoot = new URL('./skills/', import.meta.url);
const protocols = JSON.parse(await readFile(new URL('../skills/autoresearch/UPSTREAM.json', import.meta.url), 'utf8')).commands;
const workflows = {
  'plan-with-me': ['plan-with-me', 'Resolve open decisions together and publish GitHub issues'],
  'plan-for-me': ['plan-for-me', 'Research a goal and publish issues without an interview'],
  '100x': ['100x', 'Build and review a prototype in one 100x session'],
  'docs-sync': ['docs-sync', 'Check docs against source and reconcile GitHub issues'],
  orbi: ['orbi', 'Manage Orbi deployments or deliver ready issues now'],
  'update-kit': ['update-kit', 'Refresh Kit from upstream and rerun the installer'],
  autoresearch: ['autoresearch', 'Run experiments and publish actionable findings as issues'],
  'apk-get': ['apk-get', 'Build, verify and upload an ARM64 release APK'],
  'playstore-listing': ['playstore-listing', 'Create localized Google Play copy and images'],
  'test-optimizer': ['test-optimizer', 'Verify redundant tests and publish removal issues'],
  'writing-for-agents': ['writing-for-agents', 'Edit skills and agent docs for clear steps and checks'],
  'agents-md-generator': ['agents-md-generator', 'Audit or update repository instructions from evidence'],
  'ask-kit': ['ask-kit', 'Recommend one Kit command and its next step'],
  'responsive-screenshots': ['responsive-screenshots', 'Capture each viewport and measure horizontal overflow'],
  ladybird: ['ladybird', 'Read, capture or drive a page in headless Ladybird'],
  grilling: ['grilling', 'Stress-test an idea or plan in question rounds'],
  'grill-with-docs': ['grill-with-docs', 'Challenge a plan and record ADRs and glossary terms'],
  'improve-codebase-architecture': ['improve-codebase-architecture', 'Find weak module boundaries and publish warranted issues'],
  repomix: ['repomix', 'Analyze a repo and publish verified fixes as issues'],
  'bug-harvest': ['bug-harvest', 'Verify defects and publish warranted GitHub issues'],
  'autonomous-codebase-improver': ['autonomous-codebase-improver', 'Improve a repository in small, reviewed changes'],
  'split-folder': ['split-folder', 'Split one folder and verify behavior before and after'],
  'unused-code': ['unused-code', 'Publish proven dead-code cleanup issues'],
  ponytail: ['ponytail', 'Show or set the simplicity level for this conversation'],
  'ponytail-review': ['ponytail-review', 'Review a diff and its callers for regressions'],
  'ponytail-audit': ['ponytail-audit', 'Audit a repository or folder and publish warranted issues'],
  'ponytail-debt': ['ponytail-debt', 'Publish issues for triggered shortcut debt'],
  'ponytail-gain': ['ponytail-gain', 'Show upstream benchmarks for code simplification'],
  'ponytail-help': ['ponytail-help', 'Explain Ponytail commands, levels and publishing defaults'],
  impeccable: ['impeccable', 'Publish detailed UI issues; apply edits on request'],
  'forever-components': ['forever-components', 'Search Forever and adapt a selected UI component.'],
  'procedural-drawing': ['procedural-drawing', 'Render illustrations on the CPU and check repeatability'],
  genart: ['genart', 'Create seeded browser art and check repeatability'],
  genjutsu: ['genjutsu', 'Design UI motion and its reduced-motion alternative'],
  'motion-graphics': ['motion-graphics', 'Build motion graphics and verify frames by seeking'],
  'open-3d': ['open-3d', 'Build, inspect or capture procedural 3D in the browser'],
  'brand-identity': ['brand-identity', 'Compare brand directions and export the approved kit'],
  'ui-ux-pro-max': ['ui-ux-pro-max', 'Search UI styles, palettes, typography and stack guidance'],
  'game-review': ['game-review', "Review gameplay and publish GitHub issues for Orbi"],
  sakurai: ['sakurai', "Review game design using Sakurai's online materials"],
  'beautify-github-readme': ['beautify-github-readme', 'Audit a README and publish issues, or edit on request'],
  wigolo: ['wigolo', 'Search the web with Wigolo and cite verified sources'],
  heurisma: ['heurisma', 'Test a research claim against sources and counterevidence'],
  'grill-me': ['plan-with-me', 'Plan With Me challenge mode (compatibility)', 'challenge'],
  lgtm: ['lgtm', 'Accept the latest recommendation and continue'],
  goal: ['goal', 'Track one objective and verify each completion criterion'],
  unblock: ['unblock', 'Resolve issue decisions, fix PRs and merge eligible PRs'],
  'git-commit-push': ['git-commit-push', 'Commit current branch, sync and push its upstream.'],
  push: ['push', 'Commit, push and merge all branches and worktrees to main.'],
};

/** Native Pi command adapter. No subprocess, permission changes or install hooks. */
export default function register(pi) {
  const entries = Object.entries(workflows).map(([command, [skill, description, mode]]) => ({command, skill, description, mode}));
  for (const protocol of protocols) {
    entries.push({command: `autoresearch-${protocol}`, skill: 'autoresearch',
      description: `Autoresearch ${protocol}`, protocol});
  }
  for (const {command, skill, description, protocol, mode} of entries) {
    pi.registerCommand(command, {
      description,
      handler: async (args, ctx) => {
        const [first] = (args || '').trim().split(/\s+/);
        const target = skill;
        const file = new URL(`${target}/SKILL.md`, skillsRoot);
        const body = await readFile(file, 'utf8');
        const planning = ['plan-for-me', 'plan-with-me'].includes(target)
          || (target === 'autoresearch' && (protocol === 'plan' || (!protocol && first === 'plan')));
        const contract = new URL('../skills/shared/RESEARCH-PLAN.md', import.meta.url);
        const boundary = planning
          ? `Planning contract. Source: ${fileURLToPath(contract)}\n`
            + `Resolve its references from that directory.\n\n${await readFile(contract, 'utf8')}\n\n`
          : '';
        // Supply Orbi's common path up front; the host still interprets and invokes tools.
        let supplied = '';
        if (target === 'orbi') {
          for (const source of [new URL('./skills/COMMON.md', import.meta.url),
            new URL('../skills/orbi/SKILL.md', import.meta.url)]) {
            supplied += `Source: ${fileURLToPath(source)}\n`
              + `Resolve its references from ${fileURLToPath(new URL('./', source))}.\n\n`
              + `${await readFile(source, 'utf8')}\n\n`;
          }
        }
        const message = `Use this portable Kit workflow. Source: ${fileURLToPath(file)}\n`
          + boundary + supplied
          + `Resolve the workflow references from ${fileURLToPath(new URL('./', file))}.\n\n${body}\n\n`
          + (protocol ? `Selected subcommand: ${protocol}\n\n` : '')
          + (mode ? `Selected mode: ${mode}\n\n` : '')
          + `User request (preserve scope and restrictions):\n${args}`;
        pi.sendUserMessage(message, ctx.isIdle() ? undefined : {deliverAs: 'followUp'});
      },
    });
  }
}
