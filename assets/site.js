/* 영업 상태 배지(한국 시간 기준)와 클릭 측정. 스크립트가 꺼져도 영업시간 글자는 HTML에 그대로 있다. */
(function(){
  window.dataLayer=window.dataLayer||[];
  function gtag(){dataLayer.push(arguments);}
  window.gtag=gtag;
  gtag('js',new Date());
  var staff=false;
  try{
    if(/[?&]staff=1/.test(location.search))localStorage.setItem('uh_staff','1');
    if(/[?&]staff=0/.test(location.search))localStorage.removeItem('uh_staff');
    staff=localStorage.getItem('uh_staff')==='1'||location.hostname!=='daejeon-uhsang.github.io';
  }catch(e){}
  gtag('config','G-5HZ7QFKDK9',staff?{traffic_type:'internal',page_location:location.origin+location.pathname,allow_google_signals:false,allow_ad_personalization_signals:false}:{page_location:location.origin+location.pathname,allow_google_signals:false,allow_ad_personalization_signals:false});

  function ev(n,p){try{gtag('event',n,p||{});}catch(e){}}
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('[data-ev]');
    if(a)ev(a.getAttribute('data-ev'),{link_url:a.href,page_path:location.pathname});
  });

  function kst(now){
    var f=new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Seoul',weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(now||new Date());
    var o={};f.forEach(function(p){o[p.type]=p.value;});
    var wd=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].indexOf(o.weekday);
    return {wd:wd,min:(+o.hour)*60+(+o.minute)};
  }
  function toMin(s){var t=s.split(':');return (+t[0])*60+(+t[1]);}
  /* 반환: {open:true, closes:'02:00'} 또는 {open:false, opens:'17:00'} */
  window.uhStatus=function(hours,now){
    var t=kst(now),cur=t.wd*1440+t.min,W=10080,sessions=[];
    hours.forEach(function(h){h.days.forEach(function(d){
      var o=toMin(h.opens),c=toMin(h.closes);
      if(c<=o)c+=1440;
      sessions.push({s:d*1440+o,e:d*1440+c,closes:h.closes,opens:h.opens,d:d});
    });});
    for(var i=0;i<sessions.length;i++){
      var x=sessions[i];
      if((cur>=x.s&&cur<x.e)||(cur+W>=x.s&&cur+W<x.e))return {open:true,closes:x.closes};
    }
    var today=sessions.filter(function(x){return x.d===t.wd;})[0];
    return {open:false,opens:today?today.opens:''};
  };
  function badge(){
    var b=document.getElementById('badge'),h=document.getElementById('hours-data');
    if(!b||!h)return;
    var st;try{st=window.uhStatus(JSON.parse(h.textContent));}catch(e){return;}
    if(st.open){b.className='badge open';b.textContent='● 영업 중 · '+st.closes+'까지';}
    else if(st.opens){b.className='badge';b.textContent='● 지금 영업 전 — 오늘 '+st.opens+' 오픈';}
  }
  /* 소식이 14일 넘게 없으면 대문 '최근 소식' 칸 숨김 */
  function stale(){
    var s=document.getElementById('recent-news');if(!s)return;
    var li=s.querySelector('li[data-date]');if(!li)return;
    var d=new Date(li.getAttribute('data-date')+'T00:00:00+09:00');
    if((Date.now()-d.getTime())/86400000>14)s.hidden=true;
  }
  /* 소식 분류 칩 */
  function chips(){
    var bs=document.querySelectorAll('button.chip[data-cat]');if(!bs.length)return;
    bs.forEach(function(b){b.addEventListener('click',function(){
      bs.forEach(function(x){x.classList.toggle('on',x===b);x.setAttribute('aria-pressed',x===b?'true':'false');});
      var c=b.getAttribute('data-cat');
      document.querySelectorAll('.ncard').forEach(function(n){n.hidden=!!c&&n.getAttribute('data-cat')!==c;});
    });});
  }
  function init(){badge();stale();chips();setInterval(badge,30000);document.addEventListener('visibilitychange',function(){if(!document.hidden)badge();});}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
