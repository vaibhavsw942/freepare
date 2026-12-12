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
