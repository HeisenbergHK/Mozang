(()=>{const api=globalThis.browser||chrome,input=document.getElementById('file'),error=document.getElementById('error');let done=false,opened=false;
function kindOf(bytes){let png=bytes.length>8&&bytes[0]===0x89&&bytes[1]===0x50&&bytes[2]===0x4e&&bytes[3]===0x47,jpeg=bytes.length>3&&bytes[0]===0xff&&bytes[1]===0xd8&&bytes[2]===0xff;if(png)return 'image/png';if(jpeg)return 'image/jpeg';throw Error('Choose a PNG or JPEG photo')}
input.addEventListener('change',async()=>{let file=input.files&&input.files[0];if(!file)return;done=true;try{if(file.size>2*1024*1024)throw Error('Media limit: 2 MB');let bytes=new Uint8Array(await file.arrayBuffer()),type=kindOf(bytes),data=await new Promise((ok,bad)=>{let r=new FileReader();r.onload=()=>ok(String(r.result||''));r.onerror=()=>bad(Error('Could not read that file'));r.readAsDataURL(new Blob([bytes],{type}))});if(!/^data:image\/(png|jpeg);base64,/.test(data))throw Error('Could not read that file');await api.storage.session.set({mediaPick:{kind:'image',data,at:Date.now()}})}catch(e){await api.storage.session.set({mediaPick:{kind:'image',error:e.message||'Could not read that file',at:Date.now()}})}window.close()});
addEventListener('blur',()=>{opened=true});
addEventListener('focus',()=>{if(!opened||done)return;setTimeout(()=>{if(!done)window.close()},400)});
setTimeout(()=>input.click(),0);
})();
