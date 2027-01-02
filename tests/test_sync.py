import subprocess, time, json, sys, urllib.request
from playwright.sync_api import sync_playwright
import os
# пути считаются от папки репозитория: сервер раздаёт папку на уровень выше, приложение — по адресу /<имя папки>/
_REPO=os.path.abspath(os.path.join(os.path.dirname(__file__),'..')); _APP=os.path.basename(_REPO)
SH=os.path.join(_REPO,'tests','_shots'); os.makedirs(SH,exist_ok=True)
ROOT=os.path.dirname(_REPO); PORT=8765; MP=8771; URL=f'http://localhost:{PORT}/{_APP}/'; API=f'http://127.0.0.1:{MP}'
srv=subprocess.Popen([sys.executable,'-m','http.server',str(PORT),'-d',ROOT],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
mock=subprocess.Popen([sys.executable,os.path.join(_REPO,'tests','ghmock.py'),str(MP)]); time.sleep(1)
fails=[]; errors=[]
def ok(c,m):
    print(('OK   ' if c else 'FAIL ')+m)
    if not c: fails.append(m)
def remote():
    r=urllib.request.Request(API+'/repos/mrtekhnik/sync/contents/planner/index.json',headers={'Authorization':'Bearer test-token','Accept':'application/vnd.github.raw'})
    return json.loads(urllib.request.urlopen(r).read())
def api(method,path,body=None):
    r=urllib.request.Request(API+'/repos/mrtekhnik/sync'+path,method=method,data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization':'Bearer test-token','Content-Type':'application/json','Accept':'application/vnd.github+json'})
    return json.loads(urllib.request.urlopen(r).read() or b'null')
def raw(path):
    r=urllib.request.Request(API+'/repos/mrtekhnik/sync/contents/'+path,headers={'Authorization':'Bearer test-token','Accept':'application/vnd.github.raw'})
    try: return urllib.request.urlopen(r).read().decode()
    except Exception: return None
def put_file(path,content):
    head=api('GET','/git/ref/heads/main')['object']['sha']; tree=api('GET','/git/commits/'+head)['tree']['sha']
    t=api('POST','/git/trees',{'base_tree':tree,'tree':[{'path':path,'mode':'100644','type':'blob','content':content}]})
    c=api('POST','/git/commits',{'message':'seed','tree':t['sha'],'parents':[head]}); api('PATCH','/git/refs/heads/main',{'sha':c['sha'],'force':False})
with sync_playwright() as p:
    b=p.chromium.launch()
    def device(name,connect=True):
        ctx=b.new_context(viewport={'width':360,'height':740},has_touch=True,is_mobile=True,locale='ru-RU',accept_downloads=True)
        pg=ctx.new_page(); pg.on('pageerror',lambda e: errors.append(name+': '+str(e)))
        pg.add_init_script('window.__noQuietSync=true;try{localStorage.setItem("planner.reviewMode","off")}catch(e){}')  # итог недели проверяется в UI-тестах; в воскресенье вечером он закрывал бы кнопки  # автосинхронизация проверяется отдельно
        pg.add_init_script("""try{localStorage.setItem('planner.setOpen',JSON.stringify({'Вид':1,'Категории':1,'Список дня':1,'Напоминания':1,'Синхронизация через GitHub':1}))}catch(e){}""")  # группы настроек раскрыты
        pg.goto(URL); pg.evaluate(f"localStorage.setItem('mrtekhnik.sync.api','{API}')")
        if connect: pg.evaluate("localStorage.setItem('mrtekhnik.sync',JSON.stringify({repo:'mrtekhnik/sync',token:'test-token'}))")
        pg.reload(); pg.wait_for_selector('body[data-ready="1"]'); return ctx,pg
    def sync(pg):
        pg.evaluate("document.querySelector('#toast').classList.add('hidden')")
        pg.evaluate("()=>{document.querySelectorAll('.alt').forEach(e=>{const b=e.parentElement&&e.parentElement.querySelector('[data-a=x]');if(b)b.click();});}")   # сигнал о напоминании из ранних проверок (через 5 мин) мог закрыть кнопку синхронизации
        pg.locator('#syncBtn').click(); pg.wait_for_function("document.querySelector('#busy').classList.contains('hidden')&&(!document.querySelector('#toast').classList.contains('hidden')||!document.querySelector('#ov').classList.contains('hidden'))",timeout=15000)
        t=pg.inner_text('#toast') if pg.locator('#toast').is_visible() else pg.inner_text('#mbox')
        if pg.locator('#ov').is_visible(): pg.locator('#mbox .btn').last.click(); pg.wait_for_timeout(150)
        return t
    def recs(pg): return pg.evaluate("()=>new Promise(res=>{const r=indexedDB.open('planner_db');r.onsuccess=()=>{const q=r.result.transaction('items').objectStore('items').getAll();q.onsuccess=()=>{res(q.result);r.result.close();};};})")
    def by(pg,t): return next((x for x in recs(pg) if x['text']==t),None)
    def texts(pg): return sorted(x['text'] for x in recs(pg))
    def add(pg,t):
        pg.fill('#addInp',t); pg.press('#addInp','Enter'); pg.wait_for_timeout(120)
    def edit(pg,old,new=None,cat=None):
        pg.evaluate("t=>{const it=items.find(x=>x.text===t);editItem(it);}",old); pg.wait_for_selector('#mbox .f-text')
        if new: pg.fill('#mbox .f-text',new)
        if cat is not None: pg.evaluate("()=>{document.querySelector('#mbox .r-rem').open=true}"); pg.select_option('#mbox .f-cat',cat)   # категория — под «Ещё»
        pg.locator('#mbox [data-a=ok]:visible').first.click(); pg.wait_for_timeout(150)
    def settings(pg): pg.locator('#menuBtn').click(); pg.locator('#mbox [data-k=st]').click(); pg.wait_for_timeout(100)

    # подключение через настройки
    A0,a=device('A',connect=False)
    t=sync(a) if False else None
    a.locator('#syncBtn').click(); a.wait_for_timeout(200)
    ok(a.inner_text('#title')=='Настройки' and a.locator('#syRepo').is_visible(),'⟳ без подключения → настройки синхронизации')
    a.fill('#syTok','wrong'); a.locator('#sy1').click(); a.wait_for_function("document.querySelector('#syState').textContent!=='Проверка…'")
    ok('не принял токен' in a.inner_text('#syState'),'неверный токен — понятная ошибка')
    a.fill('#syTok','test-token'); a.locator('#sy1').click(); a.wait_for_function("document.querySelector('#syState').textContent.includes('✓')")
    ok('Подключено: mrtekhnik/sync (приватный) ✓' in a.inner_text('#syState'),'подключение проверено')
    # категория «Дача»
    a.locator('#catAdd').click(); a.fill('#mbox .inp','Дача'); a.locator('#mbox [data-a=ok]').click(); a.wait_for_timeout(150)
    a.go_back(); a.wait_for_timeout(150)
    for t_ in ('Дело 1','Дело 2','Дело 3'): add(a,t_)
    edit(a,'Дело 2',cat='Дача')
    B0,bp=device('B')
    # 1. первая отправка и получение
    ok('отправлено 3' in sync(a),'A: первая отправка 3 дел')
    r=remote(); ok(len(r['items'])==3 and all('r' in e and e['r']['text'] for e in r['items'].values()),'index.json: записи целиком')
    t=sync(bp); ok('получено 3' in t,'B: получено 3 — '+t)
    ok(texts(bp)==['Дело 1','Дело 2','Дело 3'] and by(bp,'Дело 2')['category']=='Дача','B: дела и категория на месте')
    ok(bp.evaluate("settings.categories.includes('Дача')"),'B: категория «Дача» в списке')
    ok('Дело 1' in bp.inner_text('#todayList'),'B: дело видно на «Сегодня»')
    # 2. правки в обе стороны
    edit(a,'Дело 1','Дело 1 (правка A)'); sync(a); t=sync(bp)
    ok(by(bp,'Дело 1 (правка A)') is not None and 'получено 1' in t,'правка A → B')
    ok(by(bp,'Дело 1 (правка A)').get('telegram') is True,'новая задача синхронизирована с telegram: true')
    a.evaluate("async()=>{const it=items.find(x=>x.text==='Дело 2');it.telegram=false;await saveItem(it);}"); sync(a); sync(bp)
    ok(by(bp,'Дело 2').get('telegram') is False,'снятая галочка (telegram: false) доходит A → B')
    ok(any(e['r'].get('telegram') is False for e in remote()['items'].values()),'telegram в index.json')
    bp.locator('#todayList .it',has_text='Дело 3').locator('.chk').click(); bp.wait_for_timeout(150); sync(bp); sync(a)
    ok(by(a,'Дело 3')['nextDue'] is None and 'done' in by(a,'Дело 3')['done'].values(),'«Готово» на B → A')
    # 3. конфликт
    edit(a,'Дело 1 (правка A)','Дело 1 вариант A'); time.sleep(0.05); edit(bp,'Дело 1 (правка A)','Дело 1 вариант B')
    sync(a); t=sync(bp)
    ok('Конфликтов: 1' in t,'конфликт — окно с объяснением')
    tb=texts(bp); ok('Дело 1 вариант B' in tb and 'Дело 1 вариант A (другая версия)' in tb,'B: обе версии сохранены: '+str(tb))
    sync(a); ok(texts(a)==texts(bp),'A получил копию — данные совпадают')
    # 4. архив и окончательное удаление
    a.evaluate("t=>doArchive(items.find(x=>x.text===t))",'Дело 1 вариант A (другая версия)'); a.wait_for_timeout(150); sync(a); sync(bp)
    ok(by(bp,'Дело 1 вариант A (другая версия)')['archived'],'архив A → B')
    a.locator('#menuBtn').click(); a.locator('#mbox [data-k=ar]').click(); a.locator('#vArchive .cl button[data-a=x]').click(); a.locator('#mbox [data-a=ok]').click(); a.wait_for_timeout(150); a.go_back(); a.wait_for_timeout(150)
    pid=[k for k,v in remote()['items'].items() if v['r']['text']=='Дело 1 вариант A (другая версия)'][0]
    t=sync(a); ok('удалено 1' in t and pid in remote()['purged'] and pid not in remote()['items'],'A: удаление навсегда ушло в purged')
    t=sync(bp); ok('удалено 1' in t and by(bp,'Дело 1 вариант A (другая версия)') is None,'B: удалено навсегда')
    # 5. удаление категории
    settings(bp); idx=bp.evaluate("settings.categories.indexOf('Дача')")
    bp.locator('#vSettings .cl').nth(idx).locator('[data-a=x]').click(); bp.locator('#mbox [data-a=ok]').click(); bp.wait_for_timeout(150); bp.go_back(); bp.wait_for_timeout(150)
    sync(bp); t=sync(a)
    ok(not a.evaluate("settings.categories.includes('Дача')") and by(a,'Дело 2')['category'] is None,'удаление категории B → A, у дела метка снята ('+t+')')
    # 6. без изменений
    ok(sync(a)=='Всё уже синхронизировано' and sync(bp)=='Всё уже синхронизировано','повторно — «Всё уже синхронизировано»')
    # 7. одновременная синхронизация
    add(a,'Новое A'); add(bp,'Новое B')
    a.evaluate("()=>{syncNow();}"); bp.evaluate("()=>{syncNow();}")
    for pg in (a,bp): pg.wait_for_function("!syncing",timeout=20000); pg.wait_for_timeout(200)
    ok(not a.locator('#ov').is_visible() and not bp.locator('#ov').is_visible(),'одновременно — без ошибок (повтор при 422)')
    sync(a); sync(bp); sync(a)
    ok(texts(a)==texts(bp) and 'Новое A' in texts(a) and 'Новое B' in texts(a),'после одновременной синхронизации данные объединились')
    # итог недели и чек-лист — синхронизируются
    a.evaluate("""async()=>{const ws=addDays(weekStartOf(todayStr()),-7),now=Date.now();await saveItem({id:'review-'+ws,kind:'review',week:ws,text:'Вывод недели',note:'',category:null,schedule:{type:'none'},remindBefore:0,remindTime:null,done:{},archived:false,created:now,telegram:false});
      const it=items.find(i=>i.text==='Новое A');it.check=[{t:'пункт 1',d:true},{t:'пункт 2',d:false}];await saveItem(it);}""")
    sync(a); sync(bp)
    ok(bp.evaluate("(items.find(i=>i.kind==='review')||{}).text")=='Вывод недели' and bp.evaluate("JSON.stringify(items.find(i=>i.text==='Новое A').check)")=='[{"t":"пункт 1","d":true},{"t":"пункт 2","d":false}]','итог недели и чек-лист пришли на второе устройство')
    ok(bp.evaluate("reviewDue()") is None,'на втором устройстве итог прошлой недели уже не всплывает')
    a.wait_for_timeout(1500); ok('Вывод недели' not in raw('reminders/planner.json'),'итог не попадает в выгрузку для бота')
    # счётчики (kind:'mark') — синхронизируются, удаление тоже; в выгрузку для бота не попадают
    a.evaluate("""async()=>{const t=todayStr();await saveItem({id:'mk-s1',kind:'mark',text:'Отпуск синх',date:addDays(t,5),end:addDays(t,12),note:'горы',category:null,schedule:{type:'none'},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),telegram:false});}""")
    sync(a); sync(bp)
    ok(bp.evaluate("JSON.stringify((items.find(i=>i.id==='mk-s1')||{}).note)")=='"горы"' and bp.evaluate("marks().length")==1,'счётчик пришёл на второе устройство')
    a.wait_for_timeout(1500); ok('Отпуск синх' not in raw('reminders/planner.json'),'счётчик не попадает в выгрузку для бота')
    bp.evaluate("async()=>{await removeItem('mk-s1');}"); sync(bp); sync(a)
    ok(a.evaluate("marks().length")==0,'удалённый счётчик удалился и на первом устройстве')
    a.evaluate("""async()=>{const t=todayStr();await saveItem({id:'rg1',kind:'task',rem:'due',rgroup:'Выпуск токенов',text:'Токен синх',note:'',category:null,schedule:{type:'yearly',every:1,day:20,month:1,start:t,since:t},remindBefore:7,remindTime:null,done:{},archived:false,created:Date.now(),telegram:true});}""")
    sync(a); sync(bp); ok(bp.evaluate("(items.find(i=>i.id==='rg1')||{}).rgroup")=='Выпуск токенов','группа напоминания пришла на второе устройство')
    a.wait_for_timeout(1500); ok('Выпуск токенов' not in raw('reminders/planner.json') and 'Токен синх' in raw('reminders/planner.json'),'в выгрузке для бота — напоминание без поля группы')
    a.evaluate("async()=>{await removeItem('rg1');}"); sync(a); sync(bp)
    a.evaluate("""async()=>{await saveItem({id:'rg-s1',kind:'rgroup',rem:'due',text:'Пустая синх',note:'',category:null,schedule:{type:'none'},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),telegram:false});}""")
    sync(a); sync(bp); ok('Пустая синх' in bp.evaluate("remGroups()"),'пустая группа напоминаний пришла на второе устройство')
    a.evaluate("async()=>{await removeItem('rg-s1');}"); sync(a); sync(bp); ok('Пустая синх' not in bp.evaluate("remGroups()"),'удалённая пустая группа удалилась и на втором')
    # напоминания — синхронизируются, выгрузка с обоих устройств одинаковая
    a.evaluate("""async()=>{const t=todayStr(),now=Date.now()-864e5;await saveItem({id:'rm1',kind:'task',rem:'time',times:['09:00','21:00'],text:'Капли',note:'',category:null,schedule:{type:'daily',start:t,since:t,until:addDays(t,1)},remindBefore:0,remindTime:null,done:{},archived:false,created:now,updated:now,telegram:true});}""")
    sync(a); sync(bp)
    ok(bp.evaluate("JSON.stringify(byId('rm1').times)")=='["09:00","21:00"]' and bp.evaluate("byId('rm1').rem")=='time','напоминание пришло на второе устройство')
    a.wait_for_timeout(1500); rf=[x for x in json.loads(raw('reminders/planner.json'))['items'] if x['text']=='Капли']
    ok(len(rf)==4 and all(x.get('expires') is True and x['time'] in ('09:00','21:00') for x in rf),'planner.json: 2 дня × 2 времени, expires: '+str(len(rf)))
    a.evaluate("async()=>{const it=byId('rm1');it.archived=Date.now();await saveItem(it);}"); a.wait_for_timeout(1500)
    ok(not [x for x in json.loads(raw('reminders/planner.json'))['items'] if x['text']=='Капли'],'в архиве — убрано из planner.json'); sync(a); sync(bp)
    # 2.35: удалили на одном устройстве — другое (не синхронизированное) не вернёт задачу в файл для бота
    a.evaluate("""async()=>{const t=todayStr();await saveItem({id:'del1',kind:'task',text:'Удалю на A',note:'',category:null,schedule:{type:'once',date:t,time:'17:05'},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});}""")
    sync(a); sync(bp); ok(bp.evaluate("!!byId('del1')"),'задача есть на обоих устройствах')
    a.evaluate("()=>{window.__noQuietSync=false;quietLast=Date.now();}"); a.evaluate("async()=>{await removeItem('del1');render();}"); a.wait_for_timeout(2500)
    ok(a.evaluate("!!quietPend"),'недавно синхронизировались — синхронизация после удаления отложена, но запланирована')
    a.evaluate("()=>{clearTimeout(quietPend);quietPend=0;quietLast=0;tgSoon();}"); a.wait_for_timeout(2500)
    ok('Удалю на A' not in raw('reminders/planner.json'),'удалили на A — убрано из файла для бота')
    bp.evaluate("()=>{window.__noQuietSync=false;quietLast=0;tgSoon();}"); bp.wait_for_timeout(3000)
    ok('Удалю на A' not in raw('reminders/planner.json') and not bp.evaluate("!!byId('del1')"),'B перед записью файла сам синхронизировался: удалённое на A не вернулось, и на B его нет')
    ms=api('GET','/_stats').get('msgs',[]); ver=a.evaluate("APP_VERSION")
    ok(any(m.startswith(f'Задачи {ver}: напоминания для бота (') for m in ms) and any(m.startswith(f'Задачи {ver}: синхронизация (') for m in ms),'в сообщениях коммитов — версия приложения: '+str(ms[-2:]))
    a.evaluate("""async()=>{const t=todayStr();await saveItem({id:'old1',kind:'task',text:'Вчера в 17:05',note:'',category:null,schedule:{type:'once',date:addDays(t,-1),time:'17:05'},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});}"""); a.wait_for_timeout(2500)
    x=[i for i in json.loads(raw('reminders/planner.json'))['items'] if i['text']=='Вчера в 17:05']
    ok(x and 'time' not in x[0] and x[0]['due']==a.evaluate("todayStr()"),'перенесённое разовое дело со временем — без time (в утренней сводке)')
    a.evaluate("async()=>{await removeItem('old1');}"); a.wait_for_timeout(1500); sync(a); sync(bp)
    # 2.41: выгрузка сразу; уход из приложения сразу после изменения — даже без синхронизации в этом запуске; ошибка — повтор сам
    a.evaluate("()=>{quietDone=false;tgLocal=false;quietLast=Date.now();}")
    a.evaluate("""async()=>{await saveItem({id:'fast1',kind:'task',text:'Сразу ушло',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});
      Object.defineProperty(document,'visibilityState',{value:'hidden',configurable:true});document.dispatchEvent(new Event('visibilitychange'));}""")
    a.wait_for_timeout(1200); ok('Сразу ушло' in raw('reminders/planner.json'),'создали и сразу ушли из приложения (синхронизации в этом запуске ещё не было) — файл записан')
    a.evaluate("()=>{Object.defineProperty(document,'visibilityState',{value:'visible',configurable:true});}")
    api('GET','/_failput/2')
    a.evaluate("async()=>{const it=byId('fast1');it.text='Сразу ушло 2';await saveItem(it);}"); a.wait_for_timeout(1500)
    ok('Сразу ушло 2' not in raw('reminders/planner.json') and a.evaluate("!!tgRetryT"),'GitHub не ответил — запланирован повтор')
    a.wait_for_timeout(22000); ok('Сразу ушло 2' in raw('reminders/planner.json') and a.evaluate("tgPending()")==False,'повтор сам (5 с, 15 с) — файл записан, без открытия приложения')
    t0=time.time(); a.evaluate("async()=>{const it=byId('fast1');it.text='Сразу ушло 3';await saveItem(it);}")
    for _ in range(30):
        if 'Сразу ушло 3' in raw('reminders/planner.json'):break
        time.sleep(0.1)
    ok(time.time()-t0<2.5,f'правка — в файле для бота меньше чем за 2,5 с ({time.time()-t0:.1f} с)')
    a.evaluate("async()=>{await removeItem('fast1');}"); a.wait_for_timeout(1200); ok('Сразу ушло' not in raw('reminders/planner.json'),'удаление — сразу убрано из файла')
    a.evaluate("()=>{window.__noQuietSync=false;quietDone=true;tgLocal=true;quietLast=0;}")
    a.evaluate("async()=>{await saveItem({id:'fast2',kind:'task',text:'Пишу, потом синхронизирую',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});}")
    a.wait_for_timeout(2500); ok('Пишу, потом синхронизирую' in raw('reminders/planner.json') and 'Пишу, потом синхронизирую' in raw('planner/index.json'),'после записи файла для бота — синхронизация (дело в общем файле)')
    a.evaluate("async()=>{await removeItem('fast2');window.__noQuietSync=true;}"); a.wait_for_timeout(2500); sync(a); sync(bp)
    # 2.42: автосинхронизация при возвращении, раз в 3 мин на ПК, пауза при открытом окне, красная точка при ошибке
    def vis(pg):
        pg.evaluate("()=>{Object.defineProperty(document,'visibilityState',{value:'visible',configurable:true});Object.defineProperty(document,'hidden',{value:false,configurable:true});document.dispatchEvent(new Event('visibilitychange'));}")
    bp.evaluate("()=>{window.__noQuietSync=false;quietLast=0;}")
    a.evaluate("async()=>{await saveItem({id:'as1',kind:'task',text:'С телефона 1',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:false});}"); sync(a)
    vis(bp); bp.wait_for_timeout(2500)
    ok(bp.evaluate("!!byId('as1')") and 'С телефона 1' in bp.inner_text('#main'),'вернулись в приложение — запись с другого устройства подтянулась и видна')
    a.evaluate("async()=>{await saveItem({id:'as2',kind:'task',text:'С телефона 2',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:false});}"); sync(a)
    bp.evaluate("()=>{quietLast=0;editItem(null);}"); bp.wait_for_selector('#mbox .f-text'); bp.locator('#mbox .f-text').focus(); vis(bp); bp.wait_for_timeout(1500)
    ok(not bp.evaluate("!!byId('as2')") and bp.evaluate("autoPend"),'открыто окно и идёт ввод — синхронизация ждёт')
    bp.locator('#mbox [data-a=c]:visible').first.click(); bp.wait_for_timeout(2500)
    ok(bp.evaluate("!!byId('as2')"),'окно закрыли — синхронизация сразу выполнилась')
    a.evaluate("async()=>{await saveItem({id:'as3',kind:'task',text:'С телефона 3',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:false});}"); sync(a)
    ok(bp.evaluate("isPC()")==False,'телефон определяется как не ПК')
    bp.evaluate("()=>{isPC=()=>true;quietLast=Date.now()-181000;}"); bp.wait_for_timeout(33000)
    ok(bp.evaluate("!!byId('as3')"),'ПК: раз в 3 минуты подтягивает изменения сам, пока приложение на экране')
    bp.evaluate("()=>{isPC=()=>false;const c=JSON.parse(localStorage.getItem('mrtekhnik.sync'));window.__goodTok=c.token;c.token='bad';localStorage.setItem('mrtekhnik.sync',JSON.stringify(c));quietLast=0;}"); vis(bp); bp.wait_for_timeout(2500)
    ok('err' in (bp.get_attribute('#syncBtn','class') or ''),'автосинхронизация не удалась (неверный ключ) — красная точка на ⟳')
    bp.evaluate("()=>{const c=JSON.parse(localStorage.getItem('mrtekhnik.sync'));c.token=window.__goodTok;localStorage.setItem('mrtekhnik.sync',JSON.stringify(c));quietLast=0;}"); vis(bp); bp.wait_for_timeout(2500)
    ok('err' not in (bp.get_attribute('#syncBtn','class') or ''),'следующая удачная — точка исчезла')
    # 2.43: на ПК курсор в пустой строке «Новое дело» синхронизации не мешает; набранный текст — ждём
    a.evaluate("async()=>{await saveItem({id:'as4',kind:'task',text:'С телефона 4',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:false});}"); sync(a)
    bp.locator('#addInp').focus(); bp.evaluate("()=>{isPC=()=>true;quietLast=Date.now()-181000;}"); bp.wait_for_timeout(33000)
    ok(bp.evaluate("!!byId('as4')"),'ПК: курсор в пустой строке «Новое дело» — синхронизация по таймеру идёт')
    a.evaluate("async()=>{await saveItem({id:'as5',kind:'task',text:'С телефона 5',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:false});}"); sync(a)
    bp.fill('#addInp','печатаю'); bp.evaluate("()=>{quietLast=Date.now()-181000;}"); bp.wait_for_timeout(33000)
    ok(not bp.evaluate("!!byId('as5')"),'ПК: в строке набран текст — синхронизация ждёт')
    bp.fill('#addInp',''); bp.locator('#addInp').evaluate('e=>e.blur()'); bp.wait_for_timeout(2500); ok(bp.evaluate("!!byId('as5')"),'вышли из строки — синхронизировалось')
    bp.evaluate("()=>{isPC=()=>false;}")
    # 2.44: лёгкая проверка изменений; телефон — раз в минуту (настройка), «только при открытии» — без проверок
    ok(bp.evaluate("syncEvery()")==60,'телефон: по умолчанию проверка раз в минуту')
    bp.evaluate("()=>localStorage.setItem('planner.syncEvery','180')"); ok(bp.evaluate("syncEvery()")==180,'есть вариант «раз в 3 минуты»'); bp.evaluate("()=>localStorage.removeItem('planner.syncEvery')")
    a.evaluate("async()=>{await saveItem({id:'as7',kind:'task',text:'С ПК 7',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:false});}"); sync(a)
    st0=api('GET','/_stats'); bp.evaluate("()=>{lastCheck=Date.now()-61000;quietLast=Date.now()-61000;}"); bp.wait_for_timeout(8000)
    ok(bp.evaluate("!!byId('as7')") and 'С ПК 7' in bp.inner_text('#main'),'телефон с открытым приложением: изменение с ПК появилось само (проверка раз в минуту)')
    gets=lambda: api('GET','/_stats')
    bp.evaluate("()=>{lastCheck=Date.now()-61000;quietLast=Date.now()-61000;}"); s1=gets(); bp.wait_for_timeout(7000); s2=gets()
    ok(s2.get('blobs',0)==s1.get('blobs',0) and s2.get('req',0)-s1.get('req',0)<=2,'изменений нет — только лёгкая проверка, без синхронизации и записей')
    bp.evaluate("()=>localStorage.setItem('planner.syncEvery','0')")
    a.evaluate("async()=>{await saveItem({id:'as8',kind:'task',text:'С ПК 8',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:false});}"); sync(a)
    bp.evaluate("()=>{lastCheck=0;quietLast=0;}"); bp.wait_for_timeout(8000); ok(not bp.evaluate("!!byId('as8')"),'«только при открытии и возвращении» — по таймеру не проверяет')
    vis(bp); bp.wait_for_timeout(2500); ok(bp.evaluate("!!byId('as8')"),'…а при возвращении — подтягивает')
    bp.evaluate("()=>localStorage.removeItem('planner.syncEvery')")
    for i in ('as7','as8'): a.evaluate(f"async()=>{{await removeItem('{i}');}}")
    # добавили на телефоне и сразу ушли из приложения — изменение успевает уйти в общий файл
    a.evaluate("()=>{window.__noQuietSync=false;quietDone=true;tgLocal=true;quietLast=Date.now();}")
    a.evaluate("""async()=>{await saveItem({id:'as6',kind:'task',text:'Добавил и ушёл',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});
      Object.defineProperty(document,'visibilityState',{value:'hidden',configurable:true});Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'));}""")
    a.wait_for_timeout(3000)
    ok('Добавил и ушёл' in raw('planner/index.json') and 'Добавил и ушёл' in raw('reminders/planner.json'),'добавили и сразу ушли из приложения — и в бот, и в общий файл (ПК увидит)')
    vis(a); a.evaluate("()=>{window.__noQuietSync=true;}")
    for i in ('as4','as5','as6'): a.evaluate(f"async()=>{{await removeItem('{i}');}}")
    for i in ('as1','as2','as3'): a.evaluate(f"async()=>{{await removeItem('{i}');}}")
    bp.evaluate("()=>{window.__noQuietSync=true;}"); sync(a); sync(bp)
    # 2.47: новые повторы (каждые N недель/месяцев, «вторая среда», окончание после N) — синхронизируются и выгружаются
    a.evaluate("""async()=>{const t=todayStr();await saveItem({id:'nr1',kind:'task',text:'Вторая среда',note:'',category:null,schedule:{type:'monthly',nth:2,wd:3,every:1,start:t,since:t,count:5},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});
      await saveItem({id:'nr2',kind:'task',text:'Раз в 2 недели',note:'',category:null,schedule:{type:'weekly',days:[wdOf(t)],every:2,start:t,since:t,until:addDays(t,60)},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});}""")
    sync(a); sync(bp)
    ok(bp.evaluate("JSON.stringify(byId('nr1').schedule)")==a.evaluate("JSON.stringify(byId('nr1').schedule)") and bp.evaluate("byId('nr2').schedule.every")==2,'новые виды повторов пришли на второе устройство без ошибок')
    a.wait_for_timeout(1500); its2={x['text']:x for x in json.loads(raw('reminders/planner.json'))['items']}
    ok(its2.get('Раз в 2 недели',{}).get('due')==a.evaluate("todayStr()") and its2.get('Раз в 2 недели',{}).get('expires') is True and 'Вторая среда' in its2,'выгружаются для бота (ближайший срок, expires у повтора)')
    for i in ('nr1','nr2'): a.evaluate(f"async()=>{{await removeItem('{i}');}}")
    sync(a); sync(bp)
    # 8. восстановление из index.json
    open(f'{SH}/index.json','w').write(json.dumps(remote()))
    C0,c=device('C',connect=False)
    c.set_input_files('#fBackup',f'{SH}/index.json'); c.wait_for_selector('#mbox [data-a=ok]')
    ok('Файл синхронизации' in c.inner_text('#mbox'),'файл синхронизации распознан')
    c.locator('#mbox [data-a=ok]').click(); c.wait_for_timeout(300); c.locator('#mbox .btn').click()
    exp=sorted(x['text'] for x in recs(a))
    ok(texts(c)==exp,'восстановление из index.json: '+str(len(exp))+' дел')
    c.locator('#menuBtn').click(); ok('Синхронизация: не настроена' in c.inner_text('#mbox'),'меню: «Синхронизация: не настроена»'); c.locator('#mbox button.ghost').click()
    a.locator('#menuBtn').click(); ok('Синхронизация: 0' in a.inner_text('#mbox') or 'Синхронизация: ' in a.inner_text('#mbox') and 'ещё не было' not in a.inner_text('#mbox'),'меню: дата синхронизации')
    a.screenshot(path=f'{SH}/sync_menu.png'); a.locator('#mbox button.ghost').click()
    settings(a); a.locator('#syncSect').scroll_into_view_if_needed(); a.screenshot(path=f'{SH}/sync_settings.png')
    ok(a.evaluate("document.documentElement.scrollWidth<=innerWidth"),'настройки без прокрутки вбок')
    # ошибки: нет сети, данные не меняются
    a.go_back(); n0=len(recs(a)); A0.set_offline(True); t=sync(a); A0.set_offline(False)
    ok('Нет связи' in t and len(recs(a))==n0,'нет интернета — понятная ошибка, данные не изменены')
    # ---- напоминания для бота: reminders/planner.json
    LAUNCH='{"version":1,"generated":"x","items":[{"id":"apps:1"}]}'; put_file('reminders/reminders.json',LAUNCH)
    a.evaluate("""async()=>{const t=todayStr();const mk=(text,sc,extra)=>saveItem({id:'tg_'+text,kind:'task',text,note:'',category:null,schedule:sc,remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true,...(extra||{})});
      await mk('Оплатить',{type:'once',date:t,time:'14:30'},{remindTime:'due'});await mk('Без даты ТГ',{type:'none'});await mk('Не в ТГ',{type:'once',date:t},{telegram:false});
      await mk('Курс',{type:'daily',start:addDays(t,-2),since:addDays(t,-2)},{remindTime:'09:00',keep:true});await mk('Курс2',{type:'daily',start:addDays(t,-2),since:addDays(t,-2)},{remindTime:'10:00'});await mk('Заранее',{type:'once',date:addDays(t,5)},{remindBefore:2});
      await mk('Вчера',{type:'once',date:addDays(t,-1)});
      await mk('Через 5 минут',{type:'once',date:t,time:'09:05'});await mk('Своё время',{type:'once',date:t,time:'18:50'},{remindTime:'07:30'});render();}""")
    a.wait_for_timeout(2000)
    f=raw('reminders/planner.json'); ok(f is not None,'reminders/planner.json записан сам, через 1–2 с после изменения')
    d=json.loads(f); its={x['text']:x for x in reversed(d['items'])}
    ok(d['version']==1 and 'T' in d['generated'] and ('+' in d['generated'][19:] or '-' in d['generated'][19:]),'формат: version 1, generated с часовым поясом')
    td=a.evaluate("todayStr()")
    o=its.get('Оплатить'); ok(o and o['id']==f'planner:tg_Оплатить:{td}T14:30' and o['source']=='planner' and o['title']=='Задачи' and o['due']==td and o['remindFrom']==td and o['time']=='14:30' and o['open']=='https://mrtekhnik.github.io/apps/?open=planner','запись задачи: id, due, remindFrom, time, open: '+json.dumps(o,ensure_ascii=False))
    ok('Без даты ТГ' not in its and 'Не в ТГ' not in its,'без даты и без отметки «Напоминать в Telegram» — не попадают')
    ok(its.get('Курс',{}).get('time')=='09:00' and its['Курс']['due']<td,'повтор: свой срок и время напоминания; просроченный остаётся')
    ok('time' not in its.get('Вчера',{'time':1}) and its['Вчера']['due']==td and its['Вчера']['id']==f'planner:tg_Вчера:{td}' and its['Вчера']['remindFrom']==td and its['Вчера'].get('expires') is True,'без времени — поля time нет; разовое вчерашнее при «переносится без пометки» (по умолчанию) — как сегодняшнее, без expires')
    a.evaluate("async()=>{settings.overdueMode='mark';await saveSettings();tgSoon();}"); a.wait_for_timeout(2000)
    i2={x['text']:x for x in json.loads(raw('reminders/planner.json'))['items']}
    ok(i2['Вчера']['due']<td and i2['Курс']['due']<td,'настройка «с пометкой» — у бота настоящий срок, «просрочено»')
    a.evaluate("async()=>{settings.overdueMode='carry';await saveSettings();tgSoon();}"); a.wait_for_timeout(2000)
    # 3.46: разовое без времени, тихо переносится — 7 дней наперёд (утренняя сводка без «просрочено», даже если приложение не открывали)
    allr=json.loads(raw('reminders/planner.json'))['items']
    vd=[x['due'] for x in allr if x['text']=='Вчера']; exp=[a.evaluate(f"addDays(todayStr(),{i})") for i in range(7)]
    ok(vd==exp and all(x.get('expires') is True and x['remindFrom']==x['due'] and x['id']==f"planner:tg_Вчера:{x['due']}" for x in allr if x['text']=='Вчера'),'разовое «тихо переносится»: запись на каждый из 7 дней, сгорает: '+str(vd))
    ok(len([x for x in allr if x['text']=='Оплатить'])==1,'разовое со временем — одна запись, как раньше')
    # важность у дела: «со вчера» / «Просрочено» — у бота настоящий срок («просрочено»), одна запись
    a.evaluate("async()=>{const it=items.find(i=>i.text==='Вчера');it.overdue='red';await saveItem(it);tgSoon();}"); a.wait_for_timeout(2000)
    i3=[x for x in json.loads(raw('reminders/planner.json'))['items'] if x['text']=='Вчера']
    ok(len(i3)==1 and i3[0]['due']<td and 'expires' not in i3[0],'важное дело («Просрочено») — у бота настоящий срок, «просрочено»')
    ok(a.evaluate("sectionOf(items.find(i=>i.text==='Вчера'),todayStr())")=='od','важное дело — в красном «Просрочено» при общей настройке «без пометки»')
    a.evaluate("async()=>{const it=items.find(i=>i.text==='Вчера');it.overdue='mark';await saveItem(it);render();}"); a.wait_for_timeout(300)
    ok(a.evaluate("sectionOf(items.find(i=>i.text==='Вчера'),todayStr())")=='day' and a.evaluate("rowHTML(items.find(i=>i.text==='Вчера'),todayStr(),'day').includes('со вчера')"),'дело с пометкой «со вчера» — в «Дне» с пометкой')
    a.evaluate("async()=>{const it=items.find(i=>i.text==='Вчера');delete it.overdue;await saveItem(it);tgSoon();}"); a.wait_for_timeout(2000)
    ok(its.get('Через 5 минут',{}).get('time')=='09:05','время дела без отдельного напоминания → time "09:05"')
    ok(its.get('Своё время',{}).get('time')=='07:30','своё время напоминания важнее времени дела → time "07:30"')
    ok(all(len(x.get('time','00:00'))==5 for x in d['items']),'time всегда ЧЧ:ММ')
    ok(its['Заранее']['remindFrom']<its['Заранее']['due'],'«напомнить заранее» → remindFrom раньше due')
    ok(raw('reminders/reminders.json')==LAUNCH,'файл лаунчера reminders.json не тронут')
    ok(its.get('Курс2',{}).get('due')==td and its['Курс2'].get('expires') is True,'повтор без «Переносить»: срок сегодня, expires: true')
    ok('expires' not in its.get('Курс',{}) and all('expires' not in v for k,v in its.items() if k not in ('Курс2',) and not ('time' not in v and v['due']==td and k!='Курс')) and its['Вчера'].get('expires') is True,'с «Переносить» и у разовых со временем / на будущее — без expires; разовое без времени на сегодня — сгорает (3.46)')
    kid=its['Курс']['id']
    a.evaluate("async()=>{const it=items.find(x=>x.text==='Курс');closeTerm(it,'done',todayStr());await saveItem(it);const o=items.find(x=>x.text==='Оплатить');closeTerm(o,'done',todayStr());await saveItem(o);const n=items.find(x=>x.text==='Вчера');n.telegram=false;await saveItem(n);render();}")
    a.wait_for_timeout(2000); its2={x['text']:x for x in json.loads(raw('reminders/planner.json'))['items']}
    ok('Оплатить' not in its2 and 'Вчера' not in its2,'выполненная и снятая с отметки — исчезли из файла')
    ok(its2.get('Курс') and its2['Курс']['id']!=kid and its2['Курс']['id'].endswith(td+'T09:00') and its2['Курс']['due']==td,'у следующего срока повтора — новый id: '+its2.get('Курс',{}).get('id',''))
    # закрыли приложение сразу после создания: запись уходит при уходе со страницы (keepalive), без ожидания открытия
    pr0=api('GET','/_stats').get('put',0)
    for nm in ('Быстро 1','Быстро 2','Быстро 3'):
        a.evaluate("async n=>{const t=todayStr();await saveItem({id:'q_'+n,kind:'task',text:n,note:'',category:null,schedule:{type:'once',date:t,time:'23:58'},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});}",nm)
    a.evaluate("()=>{Object.defineProperty(document,'visibilityState',{value:'hidden',configurable:true});document.dispatchEvent(new Event('visibilitychange'));}")
    a.wait_for_timeout(700)
    its3={x['text']:x for x in json.loads(raw('reminders/planner.json'))['items']}
    ok(all(n in its3 and its3[n].get('time')=='23:58' for n in ('Быстро 1','Быстро 2','Быстро 3')),'3 задачи подряд и сразу «закрыли» — все в planner.json за <1 с, с time')
    ok(api('GET','/_stats').get('put',0)-pr0==1,'серия изменений → одна запись')
    a.evaluate("()=>{Object.defineProperty(document,'visibilityState',{value:'visible',configurable:true});}")
    # конфликт sha (файл переписан с другого устройства) — повтор с новым sha
    put_file('reminders/planner.json','{"version":1,"generated":"x","items":[]}')
    a.evaluate("async()=>{const it=items.find(x=>x.text==='Быстро 1');it.text='Быстро 1 правка';await saveItem(it);}"); a.wait_for_timeout(2000)
    ok('Быстро 1 правка' in raw('reminders/planner.json') and a.evaluate("localStorage.getItem('planner.tgPending')")=='0','чужая запись в файл (другой sha) — повтор и запись без потерь')
    # не удалось — повтор при следующем открытии
    A0.set_offline(True); a.evaluate("async()=>{const it=items.find(x=>x.text==='Быстро 2');it.text='Быстро 2 офлайн';await saveItem(it);}"); a.wait_for_timeout(2000)
    ok(a.evaluate("localStorage.getItem('planner.tgPending')")=='1','без сети — помечено «не отправлено»')
    A0.set_offline(False); a.reload(); a.wait_for_selector('body[data-ready="1"]'); a.wait_for_timeout(2000)
    ok('Быстро 2 офлайн' in raw('reminders/planner.json'),'при следующем открытии — дописано')
    # id: дата в id = due (перенос повтора и «N раз за период» → новый id)
    a.evaluate("""async()=>{const t=todayStr();
      await saveItem({id:'idq',kind:'task',text:'Квота',note:'',category:null,schedule:{type:'times',per:'week',times:3,start:addDays(t,-10),since:addDays(t,-10)},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});
      await saveItem({id:'idr',kind:'task',text:'Повтор перенесён',note:'',category:null,schedule:{type:'daily',start:t,since:t,time:'20:00'},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true,snoozedUntil:addDays(t,1)});}""")
    a.wait_for_timeout(2000); its4={x['text']:x for x in reversed(json.loads(raw('reminders/planner.json'))['items'])}
    ok(all(x['id'].endswith(':'+x['due']+('T'+x['time'] if x.get('time') else '')) for x in its4.values()),'у всех записей дата в id совпадает с due (со временем — <due>T<time>)')
    # дело было без времени (утром ушло в сводку), потом поставили время — новый id, бот пришлёт в это время
    a.evaluate("async()=>{const t=todayStr();await saveItem({id:'tm1',kind:'task',text:'Позвонить',note:'',category:null,schedule:{type:'once',date:t},remindBefore:0,remindTime:null,done:{},archived:false,created:Date.now(),updated:Date.now(),telegram:true});render();}")
    a.wait_for_timeout(2000); i5={x['text']:x for x in reversed(json.loads(raw('reminders/planner.json'))['items'])}
    ok(i5.get('Позвонить',{}).get('id')=='planner:tm1:'+td and 'time' not in i5['Позвонить'],'без времени — id без времени (как раньше)')
    a.evaluate("async()=>{const it=byId('tm1');it.schedule={...it.schedule,time:'16:40'};await saveItem(it);render();}")
    a.wait_for_timeout(2000); i5={x['text']:x for x in reversed(json.loads(raw('reminders/planner.json'))['items'])}
    ok(i5.get('Позвонить',{}).get('id')=='planner:tm1:'+td+'T16:40' and i5['Позвонить'].get('time')=='16:40','поставили время — новый id <дата>T16:40')
    a.evaluate("async()=>{const it=byId('tm1');it.schedule={...it.schedule,time:'18:00'};await saveItem(it);render();}")
    a.wait_for_timeout(2000); i5={x['text']:x for x in reversed(json.loads(raw('reminders/planner.json'))['items'])}
    ok(i5.get('Позвонить',{}).get('id')=='planner:tm1:'+td+'T18:00' and sum(1 for x in json.loads(raw('reminders/planner.json'))['items'] if x['id'].startswith('planner:tm1:'))==1,'сменили время — снова новый id, старая запись убрана')
    ok(its4['Квота']['due']==td and its4['Квота']['id']=='planner:idq:'+td,'«N раз за период»: due и id — сегодня (новый день — новое напоминание)')
    ok(its4['Повтор перенесён']['id']=='planner:idr:'+a.evaluate("addDays(todayStr(),1)")+'T20:00','повтор, перенесённый на завтра, — новый id с завтрашней датой')
    # без сети — при следующей синхронизации
    A0.set_offline(True); a.evaluate("async()=>{const it=items.find(x=>x.text==='Заранее');it.telegram=false;await saveItem(it);}"); a.wait_for_timeout(2000)
    ok(a.evaluate("localStorage.getItem('planner.tgPending')")=='1' and 'Заранее' in raw('reminders/planner.json'),'без сети — запись отложена')
    A0.set_offline(False); sync(a); a.wait_for_timeout(1500)
    ok('Заранее' not in raw('reminders/planner.json') and a.evaluate("localStorage.getItem('planner.tgPending')")=='0','после синхронизации отложенная запись ушла')
    # всё снято — пустой список; повторно без изменений — без нового коммита
    a.evaluate("async()=>{for(const it of items.filter(x=>x.telegram===true)){it.telegram=false;await saveItem(it);}}"); a.wait_for_timeout(2000)
    ok(json.loads(raw('reminders/planner.json'))['items']==[],'пустой список — тоже нормальный файл')
    h1=api('GET','/git/ref/heads/main')['object']['sha']; a.evaluate("tgSoon()"); a.wait_for_timeout(2000)
    ok(api('GET','/git/ref/heads/main')['object']['sha']==h1,'без изменений — новых коммитов нет')
    # параллельная запись: файл задач от синхронизации не затёрт
    ok(remote()['items'] is not None,'данные синхронизации на месте')
    # 3.44: дела «Плана» с telegram:false (пришли из «Списков» раньше) — один раз включаются и уходят боту; пункты списков — нет
    a.evaluate("""async()=>{const now=Date.now(),t=todayStr(),b={note:'',category:null,remindBefore:0,remindTime:null,archived:false,created:now,updated:now,done:{}};
      await saveItem({...b,id:'tm1',kind:'task',text:'Тг-из-списка',schedule:{type:'once',date:t},telegram:false});
      await saveItem({...b,id:'tm2',kind:'task',text:'Тг-пункт',list:'Купить',schedule:{type:'none'},telegram:false});
      await tx(['meta'],'readwrite',x=>x.objectStore('meta').delete('tgMigrated2'));}""")
    a.reload(); a.wait_for_selector('body[data-ready="1"]'); a.wait_for_timeout(300)
    ok(a.evaluate("byId('tm1').telegram===true&&byId('tm2').telegram===false&&tgItems().some(i=>i.text==='Тг-из-списка')"),'дело «Дня» с выключенным Telegram (из «Списков» раньше) — включено и уходит боту; пункт списка — без изменений')
    a.evaluate("async()=>{for(const x of items.filter(i=>/^Тг-/.test(i.text)))await removeItem(x.id);render();}")
    # 3.43: «Готово» из Telegram (bot-outbox/done/planner.json) → отмечено в приложении
    def outbox(obj):
        r=urllib.request.Request(API+'/_outbox',data=json.dumps({'path':'done/planner.json','content':json.dumps(obj)}).encode(),method='POST',headers={'Content-Type':'application/json'});urllib.request.urlopen(r).read()
    a.evaluate("""async()=>{const now=Date.now()-3600e3,t=todayStr(),b={note:'',category:null,remindBefore:0,remindTime:null,archived:false,created:now,updated:now,telegram:true,done:{}};
      await saveItem({...b,id:'bo1',kind:'task',text:'Бот-разовое',schedule:{type:'once',date:t}});
      await saveItem({...b,id:'bo2',kind:'task',text:'Бот-повтор',schedule:{type:'daily',start:addDays(t,-2)}});
      await saveItem({...b,id:'bo3',kind:'task',text:'Бот-по-времени',rem:'time',times:['09:00','21:00'],schedule:{type:'daily',start:t}});
      await saveItem({...b,id:'bo5',kind:'task',text:'Бот-перенесено',schedule:{type:'once',date:addDays(t,2)}});
      await saveItem({...b,id:'bo6',kind:'task',text:'Бот-пункт',list:'Купить',schedule:{type:'none'},telegram:false,lr:{d:t,t:'10:00'}});render();}"""); a.wait_for_timeout(200)
    a.wait_for_timeout(50); td=a.evaluate("todayStr()"); at=a.evaluate("new Date().toISOString()"); a.wait_for_timeout(50)
    a.evaluate("async()=>{const now=Date.now();await saveItem({id:'bo4',kind:'task',text:'Бот-изменено',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,archived:false,created:now,updated:now,telegram:true,done:{}});}")   # изменено в приложении после нажатия в боте
    outbox({'version':1,'items':[{'id':f'planner:bo1:{td}','action':'done','at':at},{'id':f'planner:bo2:{td}','action':'done','at':at},{'id':f'planner:bo3:{td}T09:00','action':'done','at':at},
      {'id':f'planner:bo4:{td}','action':'done','at':at},{'id':f'planner:bo5:{td}','action':'done','at':at},
      {'id':f'planner:lr-bo6:{td}T10:00','action':'done','at':at},{'id':'planner:нет-такого:'+td,'action':'done','at':at},{'id':f'planner:bo1:{td}','action':'snooze','at':at}]})
    n=a.evaluate("applyBotDone()")
    st=a.evaluate("['bo1','bo2','bo4','bo5','bo6'].map(id=>isClosed(byId(id))||(byId(id).done||{})[todayStr()]==='done')")
    ok(n==4 and st==[True,True,False,False,True] and a.evaluate("!!(byId('bo3').doneT||{})[todayStr()+'T09:00']&&!(byId('bo3').doneT||{})[todayStr()+'T21:00']"),
       '«Готово» из бота: разовое, повтор за сегодня, время 09:00, пункт списка — отмечены; изменённое позже, с другой датой, чужой id, другое action — нет: '+str((n,st)))
    ok(a.evaluate("applyBotDone()")==0,'повторное чтение того же файла — ничего не меняет')
    ok(a.evaluate("!tgItems().some(i=>i.id===`planner:bo1:${todayStr()}`||i.id===`planner:bo3:${todayStr()}T09:00`)"),'отмеченное из бота ушло из файла напоминаний')
    a.evaluate("async()=>{const now=Date.now();await saveItem({id:'bo7',kind:'task',text:'Бот-при-синхронизации',note:'',category:null,schedule:{type:'once',date:todayStr()},remindBefore:0,remindTime:null,archived:false,created:now,updated:now,telegram:true,done:{}});}")
    a.wait_for_timeout(50); outbox({'version':1,'items':[{'id':f'planner:bo7:{td}','action':'done','at':a.evaluate("new Date().toISOString()")}]})
    sync(a); a.wait_for_function("isClosed(byId('bo7'))",timeout=5000)
    ok(a.evaluate("isClosed(byId('bo7'))"),'синхронизация сама подхватывает «Готово» из бота')
    outbox({'version':1,'items':[]})
    a.evaluate("async()=>{for(const x of items.filter(i=>/^Бот-/.test(i.text)))await removeItem(x.id);render();}")
    # 3.42: сгорающий повтор без времени — наперёд на 7 дней; пункт списка в дела — с Telegram
    a.evaluate("""async()=>{const now=Date.now(),t=todayStr(),y=addDays(t,-1);await saveItem({id:'rp7',kind:'task',text:'Повтор-7',note:'',category:null,schedule:{type:'daily',start:addDays(t,-3)},remindBefore:0,remindTime:null,done:{[y]:'done'},archived:false,created:now,updated:now,telegram:true});
      await addToList('Купить','Рюкзак-т');const it=items.find(i=>i.text==='Рюкзак-т');await moveTo(it,'today');await saveItem(it);render();}"""); a.wait_for_timeout(300)
    r7=a.evaluate("tgItems().filter(i=>i.id.startsWith('planner:rp7:')).map(i=>[i.due,i.remindFrom===i.due,i.expires===true])"); t0=a.evaluate("todayStr()")
    days=[x[0] for x in r7]; exp=[a.evaluate(f"addDays(todayStr(),{i})") for i in range(7)]
    ok(days==exp and all(x[1] and x[2] for x in r7),'повтор каждый день без времени: в файле 7 дней наперёд, due=remindFrom, expires: '+str(days))
    ok(a.evaluate("tgItems().some(i=>i.text==='Рюкзак-т'&&i.due===todayStr())"),'пункт из «Списков», перенесённый на сегодня, уходит боту')
    a.evaluate("async()=>{for(const x of items.filter(i=>['Повтор-7','Рюкзак-т'].includes(i.text)))await removeItem(x.id);render();}")
    # 3.38: названия и порядок списков — общие для устройств (раньше на втором устройстве — стандартные + дубли)
    a.evaluate("async()=>{settings.lists=['❗ Сделать','🛒 Купить','Выбрать'];await saveSettings();await addToList('🛒 Купить','молоко');render();}"); a.wait_for_timeout(200)
    sync(a)
    cctx,cp=device('C'); sync(cp)
    ok(cp.evaluate("listNames()")==['❗ Сделать','🛒 Купить','Выбрать'],'новое устройство: списки как на первом, без стандартных и дублей: '+str(cp.evaluate("listNames()")))
    cp.evaluate("async()=>{const l=listNames();[l[0],l[1]]=[l[1],l[0]];l[2]='Выбрать 🎯';settings.lists=l;await saveSettings();render();}"); cp.wait_for_timeout(200); sync(cp); sync(a)
    ok(a.evaluate("listNames()")==['🛒 Купить','❗ Сделать','Выбрать 🎯'],'переименование и порядок со второго устройства пришли на первое: '+str(a.evaluate("listNames()")))
    ok(a.evaluate("items.filter(isTask).every(i=>i.id!=='lists-meta')") and 'Списки' not in a.inner_text('#allList'),'служебная запись списков не видна среди дел')
    cctx.close()
    b.close()
mock.terminate(); srv.terminate()
ok(not errors,'ошибок JS нет '+'; '.join(errors[:3]))
print('\nИТОГО: ','все проверки пройдены' if not fails else f'провалено {len(fails)}')
