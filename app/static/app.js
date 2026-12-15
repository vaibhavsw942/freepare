(function(){
  var r=document.documentElement,k="z2h-theme";
  try{var s=localStorage.getItem(k);if(s)r.dataset.theme=s;}catch(e){}
  var b=document.getElementById("themeBtn");
  if(b)b.addEventListener("click",function(){
    var n=r.dataset.theme==="dark"?"light":"dark";r.dataset.theme=n;
    try{localStorage.setItem(k,n);}catch(e){}
  });
})();

document.addEventListener("click",function(e){
  document.querySelectorAll("details.menu[open]").forEach(function(d){if(!d.contains(e.target))d.removeAttribute("open");});
});

/* stop double submits: one click = one request (avoids duplicate emails) */
document.addEventListener("submit",function(e){
  var f=e.target;if(e.defaultPrevented||!f||f.method.toLowerCase()!=="post"||f.dataset.nolock)return;
  if(f.dataset.sent){e.preventDefault();return;}
  f.dataset.sent="1";
  f.querySelectorAll("button:not([type=button])").forEach(function(b){b.style.opacity=".6";b.style.pointerEvents="none";});
  setTimeout(function(){delete f.dataset.sent;f.querySelectorAll("button").forEach(function(b){b.style.opacity="";b.style.pointerEvents="";});},8000);
});
