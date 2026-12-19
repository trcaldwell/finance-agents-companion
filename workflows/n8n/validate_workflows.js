// Validates n8n workflow JSON against the installed n8n-nodes-base node definitions.
const fs = require('fs'); const path = require('path'); const w = require('n8n-workflow');
const pkg = require('n8n-nodes-base/package.json'); const base = path.dirname(require.resolve('n8n-nodes-base/package.json'));
const map = {};
for (const f of pkg.n8n.nodes) { const name = path.basename(f).replace('.node.js', ''); map[name] = f; }
function loadType(type) {
  const short = type.replace('n8n-nodes-base.', '');
  const file = Object.entries(map).find(([k]) => k.toLowerCase() === short.toLowerCase());
  if (!file) throw new Error('no node file for ' + type);
  const mod = require(path.join(base, file[1])); const C = Object.values(mod)[0]; return new C();
}
let problems = 0;
for (const f of process.argv.slice(2)) {
  const wf = JSON.parse(fs.readFileSync(f, 'utf8'));
  try { w.parseWorkflowStructure ? w.parseWorkflowStructure(wf) : null; console.log(`${f}: structure OK`); } catch (e) { problems++; console.log(`${f}: STRUCTURE ERROR ${e.message.slice(0,300)}`); }
  const names = new Set(wf.nodes.map(n => n.name));
  for (const [src, c] of Object.entries(wf.connections)) { if (!names.has(src)) { problems++; console.log('  bad connection source', src); }
    for (const out of c.main) for (const t of out) if (!names.has(t.node)) { problems++; console.log('  bad connection target', t.node); } }
  for (const n of wf.nodes) {
    let t; try { t = loadType(n.type); } catch (e) { problems++; console.log('  ', n.name, e.message); continue; }
    const desc = t.nodeVersions ? (t.nodeVersions[n.typeVersion] || {}).description : t.description;
    if (!desc) { problems++; console.log('  ', n.name, 'unknown typeVersion', n.typeVersion); continue; }
    const versions = [].concat(desc.version); if (!versions.includes(n.typeVersion)) { problems++; console.log('  ', n.name, 'version', n.typeVersion, 'not in', versions); }
    const props = desc.properties; const known = new Set(props.map(p => p.name));
    const unknown = Object.keys(n.parameters).filter(k => !known.has(k));
    const resolved = w.NodeHelpers.getNodeParameters(props, n.parameters, true, false, n, desc);
    const issues = w.NodeHelpers.getNodeParametersIssues(props, { ...n, parameters: resolved }, desc);
    const shown = Object.keys(n.parameters).filter(k => known.has(k) && !props.filter(p => p.name === k).some(p => w.NodeHelpers.displayParameter(resolved, p, n, desc)));
    const msg = [];
    if (unknown.length) msg.push('unknown params ' + unknown.join(','));
    for (const [k, v] of Object.entries(n.parameters)) {
      const ps = props.filter(p => p.name === k && p.type === 'options' && w.NodeHelpers.displayParameter(resolved, p, n, desc));
      if (ps.length && typeof v === 'string' && !v.startsWith('=') && !ps.some(p => (p.options || []).some(o => o.value === v))) msg.push(`invalid option ${k}=${v}`);
    }
    if (n.type === 'n8n-nodes-base.if' && !((n.parameters.conditions || {}).conditions || []).length) msg.push('IF has no conditions');
    if (shown.length) msg.push('params not displayed for these settings ' + shown.join(','));
    if (issues && issues.parameters) msg.push('issues ' + JSON.stringify(issues.parameters).slice(0, 300));
    if (msg.length) { problems++; console.log('  ', n.name, '(' + n.type + ' v' + n.typeVersion + '):', msg.join(' | ')); } else console.log('   ok', n.name);
  }
}
console.log(problems ? `${problems} problem(s)` : 'ALL WORKFLOWS VALID'); process.exit(problems ? 1 : 0);
