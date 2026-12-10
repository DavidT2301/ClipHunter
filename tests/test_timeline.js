const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(require('node:path').join(__dirname,'../static/index.html'),'utf8');
const code=html.slice(html.indexOf('const tlClamp='),html.indexOf('function updateTimelineCursor'));
const context={assert};
vm.runInNewContext(`const current={duration:10};const fields={t0:{value:'1'},t1:{value:'9'}};const $=id=>fields[id];const parseT=Number;const texts=[{text:'Hello',t0:2,t1:4}],imgs=[{name:'image',t0:0,t1:3}],vids=[],music={name:'music'},sounds=[{name:'effect',at:5}];`+code+`
assert.equal(JSON.stringify(timelineRange(2,4,10,20)),'[8,10]');
assert.equal(JSON.stringify(timelineRange(2,4,10,-20)),'[0,2]');
assert.equal(JSON.stringify(timelineRange(5,5,10,2)),'[7,7]');
const items=timelineItems();assert.equal(items.length,5);
items.find(x=>x.key==='text0').apply(3,6);assert.equal(texts[0].t0,3);assert.equal(texts[0].t1,6);
items.find(x=>x.key==='sound0').apply(8);assert.equal(sounds[0].at,8);
items.find(x=>x.key==='trim').apply(2,7);assert.equal(fields.t0.value,'2.00');assert.equal(fields.t1.value,'7.00');
assert.equal(items.find(x=>x.key==='music').readOnly,true);
`,context);
console.log('Timeline model tests passed');
