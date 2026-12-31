'use strict';
// The frame is same-origin and only auto-sized. No session keys, layout data,
// credentials, requests to localhost or messaging cross the frame boundary.
(() => {
 const frame=document.getElementById('roomStudioFrame');
 if(!frame)return;
 let observer=null, scheduled=false;
 function connect(){
  observer?.disconnect();
  let body;
  try{body=frame.contentDocument?.body}catch{return}
  if(!body)return;
  function resize(){
   if(scheduled)return;scheduled=true;
   requestAnimationFrame(()=>{scheduled=false;if(!body.isConnected)return;const height=Math.ceil(body.getBoundingClientRect().height)+2;
    if(height>0&&Math.abs(frame.getBoundingClientRect().height-height)>1)frame.style.height=height+'px';
   });
  }
  observer=new ResizeObserver(resize);observer.observe(body);resize();
 }
 frame.addEventListener('load',connect);
 if(frame.contentDocument?.readyState==='complete')connect();
})();
