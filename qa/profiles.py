from pathlib import Path
import vault,os,sys,zipfile
from accounting import Book
import multiprocessing as mp

def run():
    a=Path.cwd()/'state'
    src=vault.current(a)
    b=Book(src/'research')
    b.setup('17000','10','2')
    b.j.close()
    (src/'private.env').write_text('exclude')
    (src/'episodes_live').mkdir()
    (src/'episodes_live/.active.json.gz').write_bytes(b'checkpoint')
    vault.backup(src,a/'backup.zip')
    vault.restore(a,a/'backup.zip')
    other=vault.current(a)
    assert (other/'episodes_live/.active.json.gz').read_bytes()==b'checkpoint'
    assert other!=src and not (other/'private.env').exists()
    b=Book(other/'research')
    assert float(b.summary()['equity'])==17000
    b.j.close()
    vault.restore(a,src)
    old=vault.current(a)
    with zipfile.ZipFile(a/'bad.zip','w') as z:z.writestr('manifest','{"../invalid":"bad"}')
    try:vault.restore(a,a/'bad.zip')
    except ValueError:pass
    else:raise AssertionError()
    assert old==vault.current(a)
    from web import server
    from web import lab
    assert lab.dispatch(server.engine,'live',{'cmd':'全部停止'})['paused']
    assert lab.dispatch(server.engine,'home',{})['cards']==0
    print('profiles, backup, restore, migration, stop OK')
if __name__=='__main__':run()
