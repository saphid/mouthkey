// Run with node Tests/score.mjs
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'

const score=fileURLToPath(new URL('../Research/score.mjs',import.meta.url))
const folder=mkdtempSync(join(tmpdir(),'mouthkey-'))
const input=join(folder,'clips.jsonl')
const choices=[
    {text:'read the note now',video:-.75,wrong:-1},
    {text:'read a note now',video:-1,wrong:-1},
    {text:'',video:-.75,wrong:0}
]
const dev={id:'1',speaker:'d',split:'dev',ref:choices[0].text,visual:'',clean:choices,noise:choices}
// Same hypotheses, different reference. The weaker noisy lead only wins at margin zero.
const blank={...choices[2],video:-.95}
const test={...dev,id:'2',speaker:'t',split:'test',ref:choices[1].text,noise:[blank,choices[1],blank]}
try {
    writeFileSync(input,[dev,test].map(row=>JSON.stringify(row)).join('\n'))
    const result=JSON.parse(execFileSync(process.execPath,[score,input,input]))
    assert.deepEqual(result.selection,[['off',2],[.5,2],[.25,2],[.1,0],[.05,0],[.02,0],[.01,0],[0,0]])
    assert.equal(result.clean.margin,.1)
    assert.equal(result.nDev,1)
    assert.equal(result.nTest,1)
    assert.deepEqual(result.clean.edits,{words:4,base:1,small:0,greedy:4,vote:0,visual:4,match:1,mismatch:4,best:0})
    assert.equal(result.noise.edits.vote,4)
    assert.equal(result.noise.edits.match,0)
    assert.equal(result.alwaysNoise.edits.match,4)
    assert.deepEqual(result.clean.interval,[25,25])
} finally {
    rmSync(folder,{recursive:true,force:true})
}
