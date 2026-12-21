import fs from 'node:fs'
import assert from 'node:assert/strict'
const read=name=>fs.readFileSync(new URL('../Data/'+name,import.meta.url),'utf8').trim().split('\n').slice(1).map(line=>line.split(','))
const prompts = read('prompts.csv')
assert.equal(prompts.length,48)
assert.equal(new Set(prompts.map(x=>x[3])).size,48)
assert(prompts.every((r,i)=>r.length===4 && Number(r[0])===i+1 && r[1]===(i<24?'practice':'evaluation')))
const clips=read('paired-errors.csv')
assert.equal(clips.length,100)
assert.equal(new Set(clips.map(x=>x[0])).size,100)
const totals=Array(7).fill(0)
for (const row of clips) {
    assert.equal(row.length,8)
    const values=row.slice(1).map(Number)
    assert(values.every(x=>Number.isInteger(x)&&x>=0))
    assert(values[5]<=values[3] && values[6]<=values[4])
    values.forEach((x,i)=>totals[i]+=x)
}
assert.deepEqual(totals,[1445,491,1011,456,997,372,883])
console.log('Checked 48 prompts and 100 paired error records')
