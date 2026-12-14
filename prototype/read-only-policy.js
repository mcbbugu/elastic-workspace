// EW-016 pure decision contract. No filesystem access, network, mutation or process execution.
function classify(o) {
  const out=(state,reason)=>({state,reason,observedAllocatedBytes:Number.isSafeInteger(o.allocatedBytes)&&o.allocatedBytes>=0?o.allocatedBytes:null,reclaimableBytes:null,actionAllowed:false});
  if(o.protected!==false || ["source","agent_state","app_data","database","credentials","simulator"].includes(o.kind)) return out("protected","protected_or_unclassified_protection");
  if(o.scopeApproved!==true || o.noFollowVerified!==true || o.localResident!==true || o.scanComplete!==true || o.snapshotFresh!==true || o.sameVolume!==true) return out("unknown","scope_or_observation_incomplete");
  if(o.active!==false || o.revisionStable!==true) return out("hold","activity_or_revision_unresolved");
  if(!["build_artifact","dependency_cache"].includes(o.kind))return out("unknown","unsupported_kind");
  if(o.adapterVerified!==true || o.recipeVerified!==true || o.inputsAvailable!==true || o.toolchainAvailable!==true || o.restoreTested!==true || o.userEditsAbsent!==true || o.recoveryRouteVerified!==true) return out("inspect","recovery_evidence_incomplete");
  if(o.sharedAllocationUnresolved!==false || !Number.isSafeInteger(o.allocatedBytes) || o.allocatedBytes<0) return out("inspect","allocation_unresolved");
  if(!Number.isSafeInteger(o.headroomBytes)||!Number.isSafeInteger(o.requiredHeadroomBytes)||o.requiredHeadroomBytes<=0||o.headroomBytes<o.requiredHeadroomBytes)return out("hold","recovery_headroom_unresolved");
  if(o.recentUse!==false || o.reuseCostAcceptable!==true) return out("hold","reuse_cost_or_recency");
  return out("review_candidate","verified_fixture_conditions_only");
}
const good={
  "kind": "build_artifact",
  "protected": false,
  "scopeApproved": true,
  "noFollowVerified": true,
  "localResident": true,
  "scanComplete": true,
  "snapshotFresh": true,
  "sameVolume": true,
  "active": false,
  "revisionStable": true,
  "adapterVerified": true,
  "recipeVerified": true,
  "inputsAvailable": true,
  "toolchainAvailable": true,
  "restoreTested": true,
  "userEditsAbsent": true,
  "recoveryRouteVerified": true,
  "sharedAllocationUnresolved": false,
  "allocatedBytes": 1048576,
  "headroomBytes": 2097152,
  "requiredHeadroomBytes": 1048576,
  "recentUse": false,
  "reuseCostAcceptable": true
};
const cases=[
  [
    "complete",
    {},
    "review_candidate"
  ],
  [
    "dependency",
    {
      "kind": "dependency_cache"
    },
    "review_candidate"
  ],
  [
    "source",
    {
      "kind": "source"
    },
    "protected"
  ],
  [
    "Codex",
    {
      "kind": "agent_state"
    },
    "protected"
  ],
  [
    "app data",
    {
      "kind": "app_data"
    },
    "protected"
  ],
  [
    "database",
    {
      "kind": "database"
    },
    "protected"
  ],
  [
    "credential",
    {
      "kind": "credentials"
    },
    "protected"
  ],
  [
    "simulator",
    {
      "kind": "simulator"
    },
    "protected"
  ],
  [
    "explicit pin",
    {
      "protected": true
    },
    "protected"
  ],
  [
    "unknown protection",
    {
      "protected": null
    },
    "protected"
  ],
  [
    "unapproved scope",
    {
      "scopeApproved": false
    },
    "unknown"
  ],
  [
    "symlink",
    {
      "noFollowVerified": false
    },
    "unknown"
  ],
  [
    "cloud placeholder",
    {
      "localResident": false
    },
    "unknown"
  ],
  [
    "permission failure",
    {
      "scanComplete": false
    },
    "unknown"
  ],
  [
    "stale",
    {
      "snapshotFresh": false
    },
    "unknown"
  ],
  [
    "mount boundary",
    {
      "sameVolume": false
    },
    "unknown"
  ],
  [
    "active",
    {
      "active": true
    },
    "hold"
  ],
  [
    "unknown active",
    {
      "active": null
    },
    "hold"
  ],
  [
    "revision change",
    {
      "revisionStable": false
    },
    "hold"
  ],
  [
    "name only",
    {
      "adapterVerified": false
    },
    "inspect"
  ],
  [
    "recipe missing",
    {
      "recipeVerified": false
    },
    "inspect"
  ],
  [
    "dependency offline",
    {
      "inputsAvailable": false
    },
    "inspect"
  ],
  [
    "toolchain missing",
    {
      "toolchainAvailable": false
    },
    "inspect"
  ],
  [
    "restore untested",
    {
      "restoreTested": false
    },
    "inspect"
  ],
  [
    "user edit possible",
    {
      "userEditsAbsent": null
    },
    "inspect"
  ],
  [
    "recovery route lost",
    {
      "recoveryRouteVerified": false
    },
    "inspect"
  ],
  [
    "clone/shared unknown",
    {
      "sharedAllocationUnresolved": true
    },
    "inspect"
  ],
  [
    "size invalid",
    {
      "allocatedBytes": -1
    },
    "inspect"
  ],
  [
    "quota",
    {
      "headroomBytes": 0
    },
    "hold"
  ],
  [
    "unknown reserve",
    {
      "requiredHeadroomBytes": null
    },
    "hold"
  ],
  [
    "recent access",
    {
      "recentUse": true
    },
    "hold"
  ],
  [
    "expensive rebuild",
    {
      "reuseCostAcceptable": false
    },
    "hold"
  ],
  [
    "unrecognized",
    {
      "kind": "other"
    },
    "unknown"
  ]
];
function runTests(){
  const rows=cases.map(([id,patch,expected])=>{const input={...good,...patch};const actual=classify(input);return {id,input,expected,actual,pass:actual.state===expected&&actual.actionAllowed===false&&actual.reclaimableBytes===null}});
  // Removing ANY required evidence from the otherwise eligible input must not preserve eligibility.
  const missing=Object.keys(good).map(key=>{const input={...good};delete input[key];const actual=classify(input);return {key,input,actual,pass:actual.state!=="review_candidate"&&!actual.actionAllowed&&actual.reclaimableBytes===null}});
  if([...rows,...missing].some(x=>!x.pass))throw Error("contract regression");
  return {schema:1,scope:"synthetic pure policy contract; no filesystem or macOS calls",rows,missing,checks:rows.length+missing.length};
}
if(typeof module!=='undefined')module.exports={classify,runTests};
if(typeof require!=='undefined'&&require.main===module)console.log(JSON.stringify(runTests(),null,2));
