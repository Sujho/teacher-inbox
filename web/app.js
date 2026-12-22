const $ = selector => document.querySelector(selector);
const messages = $("#messages"), composer = $("#composer"), flow = $("#flow");
const modal = $("dialog"), fields = $("#fields"), promptBox = $("textarea");
let archive, workspace, current, selection, busy = false;

function add(parent, tag, text="", cls="") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  parent.append(node);
  return node;
}

async function api(path, body) {
  const response = await fetch(path, body ? {
    method:"POST", headers:{"Content-Type":"application/json","X-Sujho":"local"},
    body:JSON.stringify(body)
  } : {});
  if (!response.headers.get("Content-Type")?.includes("application/json"))
    throw Error("Cannot reach the local inbox. Restart the app and refresh.");
  const result = await response.json();
  if (!response.ok) throw Error(result.error);
  return result;
}

function navigation() {
  const nav = $("nav");
  nav.replaceChildren();
  function entry(item, key, label, symbol) {
    const b = add(nav, "button");
    b.setAttribute("aria-current", key === selection);
    add(b,"span",symbol,"icon");
    add(add(b,"div",item.title),"small",label);
    b.onclick = () => show(key).catch(showError);
    b.disabled = busy;
  }
  if (workspace.chats.length) {
    add(nav,"h3","My chats");
    workspace.chats.forEach(t=>entry(t,t.id,"Local chat","S"));
  }
  add(nav,"h3","Conversations · May – June");
  archive.forEach((t,i)=>entry(t,i,t.subject+" · "+t.date,t.ref));
}

function bubble(item, mine) {
  const box = add(messages,"div","","bubble"+(mine?" mine":""));
  if (item.event) add(box,"span",item.event,"stamp");
  if (item.archived) add(box,"span",item.title,"file");
  if (item.file) {
    const link=add(box,"a",item.title,"file");
    link.href="/api/"+current.id+"/"+item.file;
    link.target="_blank";
    link.rel="noopener";
    if (!item.file.endsWith(".pdf")) {
      const img=add(box,"img");
      img.src=link.href;
      img.alt=item.title;
    }
  }
  if (item.text) add(box,"div",item.text);
  if (item.form) {
    const button=add(box,"button","Open form");
    button.onclick=()=>openForm(item.form);
  }
}

function draw() {
  const live=!!current.id;
  $("h1").textContent=current.title;
  $("#subtitle").textContent=live ? current.teacher.subjects.join(", ")+" · Grade "+current.teacher.grades.join(", ") :
    [current.ref, current.subject, current.grade && "Grade "+current.grade, current.date].filter(Boolean).join(" · ");
  $("#profile").hidden=!live||!workspace.live;
  $("#badge").textContent=live?"Local chat":"Archive";
  $("#archive").hidden=live;
  composer.hidden=!live||!workspace.live;
  messages.replaceChildren();
  if (!current.turns.length) add(messages,"div","Start a conversation with Sujho.","muted");
  for (const turn of current.turns) {
    turn.sent.forEach(m=>bubble(m,true));
    if (turn.reaction) add(messages,"div",turn.reaction,"reaction");
    turn.received.forEach(m=>bubble(m,false));
    if (turn.trace) {
      const trace=add(messages,"details");
      add(trace,"summary","Inspect turn · "+turn.route+" · "+turn.trace.seconds+"s");
      add(trace,"pre",JSON.stringify(turn.trace,null,2));
    }
  }
  messages.scrollTop = live ? messages.scrollHeight : 0;
  $("#status").textContent=workspace.live ? "" : "Offline · Restart the server and enter an API key for live chat.";
  navigation();
}

async function show(key) {
  if (busy) return;
  selection=key;
  const value=typeof key==="number" ? archive[key] : await api("/api/"+key);
  if (selection!==key) return;
  current=value;
  document.body.classList.remove("inbox");
  composer.reset();
  $("#files").replaceChildren();
  promptBox.style.height="";
  draw();
}

function showError(err) { $("#status").textContent=err.message; }

async function post(data) {
  if (busy) return;
  busy=true;
  $("#status").textContent="Working…";
  $("main header").inert=composer.inert=$("aside").inert=messages.inert=true;
  try {
    current=await api("/api",data);
    selection=current.id;
    workspace=await api("/api");
    document.body.classList.remove("inbox");
    composer.reset();
    $("#files").replaceChildren();
    promptBox.style.height="";
    draw();
  } finally {
    busy=false;
    $("main header").inert=composer.inert=$("aside").inert=messages.inert=false;
    navigation();
  }
}

async function filesFrom(input,label) {
  return Promise.all(Array.from(input.files, file=>new Promise((resolve,reject)=>{
    if (file.size>10*1024*1024) return reject(Error("Choose files under 10 MB."));
    const reader=new FileReader();
    reader.onload=()=>resolve({name:file.name,mime:file.type,data:reader.result.split(",")[1],label});
    reader.onerror=()=>reject(Error("Could not read the file."));
    reader.readAsDataURL(file);
  })));
}

function field(title, tag, value="", options) {
  const wrapper=add(fields,"label",title);
  const control=add(wrapper,tag);
  if (options) for (const [id,name] of Object.entries(options)) control.add(new Option(name,id));
  control.value=value;
  control.required=true;
  return control;
}

function openForm(action) {
  if (busy) return;
  const route=action.route, creating=route==="new";
  fields.replaceChildren();
  $("dialog p").textContent="";
  let payload;
  if (route==="reset" || creating) {
    const teacher=creating?{name:"Sam",grades:[7],subjects:["Mathematics"]}:current.teacher;
    $("h2").textContent=creating?"New chat":"Teacher profile";
    const name=field("Name","input",teacher.name);
    const grades=field("Grades · comma separated","input",teacher.grades.join(", "));
    const subjects=field("Subjects · comma separated","input",teacher.subjects.join(", "));
    name.maxLength=60;
    payload=()=>{
      const nums=grades.value.split(",").map(Number);
      const list=subjects.value.split(",").map(s=>s.trim()).filter(Boolean);
      if (!nums.every(n=>Number.isInteger(n)&&n>=1&&n<=12)||!list.length||!name.value.trim())
        throw Error("Enter a name, grades 1–12 and a subject.");
      return {teacher:{name:name.value.trim(),grades:nums,subjects:list}};
    };
  } else if (route==="documents") {
    $("h2").textContent="Create a document";
    const kind=field("Document type","select",action.kind,{homework:"Homework / Practice",test:"Test / Quiz",notes:"Notes / Revision",lesson_plan:"Lesson plan"});
    const request=field("What should this be about?","textarea",action.requestText);
    request.rows=4;
    request.maxLength=300;
    const level=field("Difficulty","select",action.difficulty||"medium",{easy:"Easy",medium:"Medium",hard:"Hard",mixed:"Mixed"});
    kind.onchange=()=>{level.parentElement.hidden=level.disabled=!["homework","test"].includes(kind.value);};
    kind.onchange();
    const details=field(action.detailsPrompt,"textarea");
    details.required=false;
    details.maxLength=2000;
    payload=()=>({kind:kind.value,text:request.value,difficulty:level.disabled?null:level.value,details:details.value});
  } else {
    $("h2").textContent="Grade a submission";
    const inputs=["Question paper","Marking guide","Student work"].map(label=>{
      const input=field(label,"input");
      input.type="file";
      input.multiple=true;
      input.accept=".png,.jpg,.jpeg,.pdf";
      input.required=label==="Student work";
      return {input,label};
    });
    payload=async()=>({text:action.requestText,files:(await Promise.all(inputs.map(x=>filesFrom(x.input,x.label)))).flat()});
  }
  $("#submit").textContent={new:"Start chat",reset:"Save profile",documents:"Make document",grade:"Grade work"}[route];
  flow.onsubmit=async event=>{
    event.preventDefault();
    $("#submit").disabled=true;
    try {
      const data=await payload();
      const request=creating?data:{id:current.id,message:{route,...data}};
      $("dialog p").textContent="Working…";
      await post(request);
      modal.close();
    } catch(err) {
      $("dialog p").textContent=err.message;
      showError(err);
    } finally { $("#submit").disabled=false; }
  };
  modal.showModal();
}

$("#back").onclick=()=>document.body.classList.add("inbox");
$("#close").onclick=()=>modal.close();
$("#profile").onclick=()=>openForm({route:"reset"});
$("#new").onclick=()=>openForm({route:"new"});
$("#uploads").onchange=()=>{
  const input=$("#uploads");
  $("#files").textContent=Array.from(input.files,f=>f.name).join(", ");
  if(input.files.length) {
    const clear=add($("#files"),"button","Clear");
    clear.type="button";
    clear.onclick=()=>{input.value="";$("#files").replaceChildren();};
  }
};
promptBox.oninput=()=>{promptBox.style.height="auto";promptBox.style.height=promptBox.scrollHeight+"px";};
promptBox.onkeydown=e=>{
  if (e.key==="Enter"&&!e.shiftKey&&!e.isComposing) {e.preventDefault();composer.requestSubmit();}
};
composer.onsubmit=async e=>{
  e.preventDefault();
  if (busy) return;
  try {
    const files=await filesFrom($("#uploads"),"Attachment");
    const text=promptBox.value.trim();
    if (text||files.length) await post({id:current.id,message:{text,files}});
    promptBox.focus();
  } catch(err) {showError(err);}
};
async function init() {
  [archive,workspace]=await Promise.all([api("/examples.json"),api("/api")]);
  $("#new").disabled=!workspace.live;
  await show(workspace.chats[0]?.id??0);
}
init().catch(showError);
