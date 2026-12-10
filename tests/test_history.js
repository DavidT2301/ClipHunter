const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(require('node:path').join(__dirname,'../static/index.html'),'utf8');
const code=html.slice(html.indexOf('const historyByClip='),html.indexOf('function restoreSnapshot('));
vm.runInNewContext(`let current={id:'a'};const fields={undo:{},redo:{}};const $=id=>fields[id];`+code+`
recordHistory('start');recordHistory('change');recordHistory('change');
assert.equal(historyState().past.length,1);assert.equal(historyState().present,'change');
historyState().future=['future'];recordHistory('new');assert.equal(historyState().future.length,0);
for(let i=0;i<60;i++)recordHistory(String(i));assert.equal(historyState().past.length,50);
current={id:'b'};recordHistory('other');assert.equal(historyState().past.length,0);
current={id:'a'};assert.equal(historyState().present,'59');
`,{assert});
console.log('History isolation, deduplication, branch invalidation and bound passed');
