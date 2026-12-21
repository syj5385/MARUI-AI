// Job and SDK protocol. Only the disposable Tool Runner evaluates user code.
const fs=require("node:fs"), readline=require("node:readline");
const messages=readline.createInterface({input:process.stdin,crlfDelay:Infinity})[Symbol.asyncIterator]();
const read=async()=>JSON.parse((await messages.next()).value);
const emit=data=>process.stdout.write(JSON.stringify(data)+"\n");
console.log=console.info=console.error;
async function main(){
 const payload=await read();
 const secrets=payload.private_input?await read():{};
 const test=payload.synthetic;
 const files=test?test.files:payload.files;
 const code=files.map(file=>file.source).join("\n");
 fs.symlinkSync("/opt/modules/node_modules","/tmp/node_modules");
 let run;
 if(/^\s*(export|import)\s/m.test(code)){
   fs.writeFileSync("/tmp/tool.mjs",code);
   const api=await import("file:///tmp/tool.mjs");
   run=api.run||api.default;
 }else{
   fs.writeFileSync("/tmp/tool.cjs",code+"\n;if(typeof run==='function')module.exports.run=run;");
   const api=require("/tmp/tool.cjs");
   run=api.run||api;
 }
 let queue=Promise.resolve();
 const ops=new Set(), fields=new Set();
 const operation=(name,args={})=>{
   const answer=queue.then(async()=>{
     if(name==="gateway.secret"){
       if(test?.fields.includes(args.field)){
         fields.add(args.field);
         return {value:"synthetic-fixture"};
       }
       if(!Object.hasOwn(secrets,args.field))throw Error("credential_required");
       return {value:secrets[args.field]};
     }
     if(test){
       if(!Object.hasOwn(test.mocks,name))throw Error("mock_unavailable");
       ops.add(name);
       return test.mocks[name];
     }
     if(name==="gateway.network")return {live:!payload.local_private};
     emit({operation:name,arguments:args});
     const reply=await read();
     if(!reply.ok)throw Error(reply.error);
     return reply.value;
   });
   queue=answer.catch(()=>{});
   return answer;
 };
 let result;
 if(test){
   const values=[], trace=[];
   for(const arg of test.inputs){
     values.push(await (test.permissions.length?
       run({entry:test.name,arguments:arg},operation):run(arg)));
     await queue;
     trace.push({operations:[...ops],fields:[...fields]});
     ops.clear();
     fields.clear();
   }
   result={values,trace};
 }else result=await (payload.bridge?run(payload.input,operation):run(payload.input));
 await queue;
 if(!result||typeof result!=="object"||Array.isArray(result))throw Error("invalid_skill_response");
 emit({result});
}
main().catch(()=>emit({result:{error:"script_exception"}})).finally(()=>{process.stdin.destroy();});
