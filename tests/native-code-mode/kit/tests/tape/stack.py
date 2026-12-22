def simulate(case):
    program,word,bound=case
    rules={(pc,s):(value,d,t) for pc,s,value,d,t in programs[program]}
    left,right=[],list(reversed(word[1:]))
    here=word[0] if word else '_'
    q='a'
    i=k=0
    while k<bound and (q,here) in rules:
        digit,move,q=rules[q,here]
        put,take=(left,right) if move==1 else (right,left)
        put.append(digit)
        here=take.pop() if take else '_'
        i+=move
        k+=1
    cells=left+[here]+right[::-1]
    result=[q,str(i),str(k),'limit' if (q,here) in rules else 'halt']
    return ','.join(result+[str(j)+v for j,v in enumerate(cells,i-len(left)) if v!='_'])
print('\n'.join(simulate(x) for x in corpus))
