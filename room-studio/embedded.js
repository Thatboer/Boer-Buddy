'use strict';
// Only the explicit full-window action transfers a layout through existing
// same-origin browser storage. The session key is never copied or forwarded.
document.getElementById('fullEditor')?.addEventListener('click',event=>{
 document.getElementById('save')?.click();
 if(document.getElementById('status')?.textContent!=='Saved in this browser.'){
   event.preventDefault();
   document.getElementById('status').textContent='Could not save in this browser. Export the design before opening the full editor.';
 }
});
