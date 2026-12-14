// Optional offline-viewer smoke test: node verify_viewer.cjs
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'review_index.html'),'utf8');
const script=source.match(/<script>([\s\S]*?)<\/script>/)[1];
const elements=Object.fromEntries(['q','scope','market','body','count','card','plink'].map(k=>['#'+k,{value:k==='scope'?'all':'',innerHTML:'',textContent:''}]));
const headers=['rank','ticker','issuer','trades','turnover'].map(k=>({dataset:{sort:k}}));
let clickable=[];
const document={querySelector:s=>elements[s],querySelectorAll:s=>{
  if(s==='[data-sort]')return headers;
  if(s==='[data-t]'){clickable=[...elements['#body'].innerHTML.matchAll(/data-t="([^"]+)"/g)].map(m=>({dataset:{t:m[1]}}));return clickable;}
  throw new Error('Unexpected selector '+s);
}};
const context=vm.createContext({document});vm.runInContext(script,context);
assert.equal(clickable.length,195);
elements['#scope'].value='watch';elements['#scope'].onchange();assert.equal(clickable.length,24);
const selected=vm.runInContext('data.filter(x=>x.rank)',context);
assert(selected.every(x=>x.price>0&&x.price<=({USD:300,KZT:50000})[x.currency]));
for(const t of ['VZ_KZ','CCBNp','F_KZ'])assert(selected.some(x=>x.ticker===t));
for(const t of ['AAPL_KZ','META_KZ','MSFT_KZ'])assert(!selected.some(x=>x.ticker===t));
assert.match(elements['#body'].innerHTML,/47\.92 USD/);
elements['#scope'].value='all';elements['#q'].value='CCBNp';elements['#q'].oninput();assert.equal(clickable.length,1);
clickable[0].onclick();assert.match(elements['#card'].innerHTML,/<h2>CCBNp/);assert.match(elements['#plink'].innerHTML,/tickers\/CCBNp\/profile.md/);
assert.match(elements['#card'].innerHTML,/<table>/);
console.log('PASS: 195 cards render; watchlist filter returns 24; exact preferred ticker search, profile selection and table rendering work.');
