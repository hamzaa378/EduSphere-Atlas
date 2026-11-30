// A single pass selects the next deadline without sorting or repeated parsing.
export function nextAssignmentDeadline(assignments, now=Date.now()){
  let best=null, bestTime=Infinity
  for(const assignment of assignments){
    if(!assignment?.due_date)continue
    const time=Date.parse(assignment.due_date)
    if(Number.isFinite(time)&&time>=now&&time<bestTime){best=assignment;bestTime=time}
  }
  return best
}
