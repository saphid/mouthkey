// Run with Node.js 20+. No libraries required.
import fs from 'node:fs'
import assert from 'node:assert/strict'

export function distance(ref, text) {
    if(ref===text) return 0
    const a=ref.trim().split(/\s+/).filter(Boolean)
    const b=text.trim().split(/\s+/).filter(Boolean)
    // Only the words between the common prefix and suffix need alignment.
    while(a.length && b.length && a.at(-1)===b.at(-1)){
        a.pop()
        b.pop()
    }
    let start=0
    while(start<a.length && start<b.length && a[start]===b[start]) start++
    a.splice(0,start)
    b.splice(0,start)
    let last=Array.from({length:b.length+1},(_,i)=>i)
    for (let i=0;i<a.length;i++){
        const next=[i+1]
        for(let j=0;j<b.length;j++)
            next.push(Math.min(last[j]+(a[i]!==b[j]),1+last[j+1],1+next[j]))
        last=next
    }
    return last[b.length]
}
function pick(row,mode,margin,signal) {
    const candidates=row[mode]
    let best=candidates[1]
    // Only change small.en's answer when there is visual evidence.
    for(const index of [0,2])
        if(candidates[index][signal]>best[signal]) best=candidates[index]
    return best[signal]-candidates[1][signal]>margin ? best : candidates[1]
}
function withErrors(row) {
    // Margins and audio conditions can select the same transcript for this clip.
    const edits=new Map()
    function errors(text) {
        if(!edits.has(text)) edits.set(text,distance(row.ref,text))
        return edits.get(text)
    }
    return {...row,errors}
}
function counts(row,mode,margin) {
    const err=choice=>row.errors(choice.text)
    const [base,small,greedy]=row[mode]
    return {words:row.ref.split(' ').length, base:err(base), small:err(small),
        greedy:err(greedy), vote:err(greedy.text===base.text ? base : small),
        visual:row.errors(row.visual), match:err(pick(row,mode,margin,'video')),
        mismatch:err(pick(row,mode,margin,'wrong')), best:Math.min(...row[mode].map(err))}
}
const add=rows=>Object.fromEntries(Object.keys(rows[0]).map(k=>[k,rows.reduce((a,b)=>a+b[k],0)]))
function summarize(rows,mode,margin) {
    const clips=rows.map(r=>counts(r,mode,margin))
    const people=Array.from(new Set(rows.map(r=>r.speaker))).sort()
    const totals=add(clips)
    const speaker=people.map(person=>add(clips.filter((_,i)=>rows[i].speaker===person)))
    let seed=20261221
    const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/2**32}
    const diffs=Array.from({length:10000},()=>{
        let error=0,words=0
        for(const _ of people) {
            const r=speaker[Math.floor(random()*speaker.length)]
            words+=r.words
            error+=r.match-r.small
        }
        return 100*error/words
    }).sort((a,b)=>a-b)
    return {margin:margin===Infinity?'off':margin,clips:rows.length,speakers:people.length,
        better:clips.filter(x=>x.match<x.small).length,worse:clips.filter(x=>x.match>x.small).length,
        tied:clips.filter(x=>x.match===x.small).length,edits:totals,
        interval:[diffs[249],diffs[9749]],perSpeaker:speaker}
}
function run() {
    const records=process.argv.slice(2).flatMap(f=>fs.readFileSync(f,'utf8').trim().split('\n').map(x=>JSON.parse(x)))
    const unique=new Map()
    for(const r of records) {
        if(unique.has(r.id)) assert.deepEqual(unique.get(r.id),r)
        else unique.set(r.id,r)
    }
    const data=Array.from(unique.values(),withErrors)
    const development=data.filter(r=>r.split==='dev'),test=data.filter(r=>r.split==='test')
    assert(development.length && test.length)
    const developmentSpeakers=new Set()
    for(const row of development) developmentSpeakers.add(row.speaker)
    assert(!test.some(t=>developmentSpeakers.has(t.speaker)))
    function tune(margin){
        let total=0
        for(const row of development)
            for(const mode of ['clean','noise'])
                total+=row.errors(pick(row,mode,margin,'video').text)
        return total
    }
    // One threshold for both conditions, ties keep the more conservative value.
    const grid=[Infinity,.5,.25,.1,.05,.02,.01,0]
    const selection=grid.map(m=>[m,tune(m)])
    const [margin]=selection.reduce((best,item)=>item[1]<best[1]?item:best)
    console.log(JSON.stringify({selection:selection.map(([m,n])=>[m===Infinity?'off':m,n]),
        nDev:development.length,nTest:test.length,
        clean:summarize(test,'clean',margin),noise:summarize(test,'noise',margin),
        alwaysClean:summarize(test,'clean',0),alwaysNoise:summarize(test,'noise',0)},null,2))
}
run()
