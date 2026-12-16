"""Leitura rápida entre recolhas: de 2 em 2 minutos, durante o tempo em que a execução antes ficava parada.

Para que os alertas de sinais ao vivo cheguem em cerca de 2 minutos em vez de 10. Só leitura, como o reader.
- Uma só ligação ao Telegram por execução, mantida aberta entre leituras (não entra e sai a cada leitura).
- Cada leitura pede só as últimas FAST_RECENT mensagens; a recolha completa (reader) continua a reler as 400.
- Quando há mensagens novas, refaz o relatório e envia os avisos. Sem novidades, não faz nada.
- Pára as leituras perante perda definitiva de autorização ou duas falhas consecutivas.
- Mantém a espera até ao fim da janela e sai com FAILED_EXIT perante essas falhas, ou perante erro de arranque,
  relatório ou avisos. O workflow tolera esse código e continua a cadeia.
"""
import asyncio, json, os, pathlib, shutil, sys, time
from datetime import datetime, timezone

from . import authorization_events, reader
from .store import append_versions, data_dir
from .telegram_diagnostics import check_background_rpc_error, diagnosed_session, error_fields, is_definitive_auth_error

WATCH_SECONDS = int(os.environ.get('WATCH_SECONDS', '480'))
INTERVAL = int(os.environ.get('WATCH_INTERVAL', '120'))
FAST_RECENT = int(os.environ.get('WATCH_RECENT', '40'))
FAILED_EXIT = 3
# The workflow kills this step at 540 s. A refresh (report + notices) starts only when its measured duration still fits
# before HARD_SECONDS; otherwise the read data is published by the next step and the next collection reports it.
# A refresh killed mid-way leaves a pushed intent unsent (`uncertain`): never a duplicate, but a lost notice.
HARD_SECONDS = int(os.environ.get('WATCH_HARD_SECONDS', '525'))
REFRESH_ESTIMATE = int(os.environ.get('WATCH_REFRESH_ESTIMATE', '240'))
# Prazo dentro do job (collect.yml, timeout-minutes: 18). Medido desde GOAL_ROI_JOB_STARTED_UTC (primeiro passo). Depois
# das leituras rápidas ainda correm a publicação, a verificação e o lançamento da recolha seguinte (até 85 s): JOB_DEADLINE
# deixa-lhes 4,5 min. Sem este prazo, quando os passos anteriores demoravam ~10 min, os 540 s das leituras passavam o
# limite do job, o GitHub cancelava-o e a recolha seguinte nunca era lançada (paragens de horas em 28-29/11/2026).
JOB_DEADLINE = int(os.environ.get('WATCH_JOB_DEADLINE_SECONDS', '810'))
END_MARGIN = 15   # segundos entre o fim das leituras e o prazo, para desligar do Telegram


def budget(started=None, now=None, deadline=None):
    """-> segundos que as leituras rápidas ainda podem usar dentro do job, ou None sem hora de início válida."""
    started = os.environ.get('GOAL_ROI_JOB_STARTED_UTC', '') if started is None else started
    deadline = JOB_DEADLINE if deadline is None else deadline
    try:
        began = datetime.fromisoformat(started.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    if began.tzinfo is None:
        return None
    now = datetime.now(timezone.utc) if now is None else now
    return max(0.0, deadline - (now - began).total_seconds())


def limits(left):
    """-> (total, hard): duração das leituras e prazo dos relatórios, cortados pelo tempo que resta no job."""
    if left is None:
        return WATCH_SECONDS, HARD_SECONDS
    usable = max(0, int(left) - END_MARGIN)
    return min(WATCH_SECONDS, usable), min(HARD_SECONDS, usable)


class WatchStopped(RuntimeError):
    """As leituras rápidas pararam (falhas seguidas) ou o relatório/avisos falharam; a espera e a cadência mantêm-se."""


async def rounds(read, on_new, sleep=asyncio.sleep, clock=time.monotonic, total=None, every=None, problems=None,
                 hard=None, estimate=REFRESH_ESTIMATE):
    """Chama read() a cada `every` segundos até `total`; on_new() quando read() devolve linhas novas. -> leituras feitas.
    problems (lista, opcional): recebe 'reads_stopped' e/ou 'report_failed' para o código de saída."""
    total, every = WATCH_SECONDS if total is None else total, INTERVAL if every is None else every
    start, done, fails, k = clock(), 0, 0, 1
    refreshed = pending = False
    failures = 0
    longest = estimate
    authorization_error = None

    def fits():
        if hard is None or clock() - start + longest <= hard:
            return True
        print('WATCH_REFRESH_DEFERRED')
        return False

    def update():
        nonlocal refreshed, pending, failures, longest
        if not fits():
            return
        began = clock()
        try:
            on_new()
        except Exception as exc:
            pending = True
            failures += 1
            print('WATCH_REPORT_FAILED', *error_fields(exc))
        else:
            refreshed, pending, failures = True, False, 0
            print('WATCH_REPORT_COMPLETED')
        finally:
            longest = max(longest, clock() - began)

    while k * every <= total and fails < 2:
        wait = start + k * every - clock()
        if wait > 0:
            await sleep(wait)
        k += 1
        if pending and failures < 2:
            update()
        try:
            added = await read()
        except Exception as exc:
            fails += 1
            print('WATCH_READ_FAILED', *error_fields(exc))
            if is_definitive_auth_error(exc):
                authorization_events.loss(exc)
                authorization_error = exc
                break
            continue
        fails, done = 0, done + 1
        if added and failures < 2:
            update()
    if fails >= 2 and problems is not None:
        problems.append('reads_stopped')
    if done and (not refreshed or pending) and failures < 2:
        update()
    if pending and problems is not None:
        problems.append('report_failed')
    if authorization_error is not None:
        raise authorization_error
    return done


def write_report(path, rep):
    """Grava o relatório no MESMO formato de `python -m scangoal.report` (indent=1). Com formatos diferentes (uma linha
    aqui, indentado na recolha completa), cada recolha regravava o ficheiro inteiro e o Git não aproveitava as diferenças:
    ~110 KB por versão em vez de ~13 KB (medido a 29/11/2026 com versões reais, depois de git gc)."""
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(rep, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def refresh(publisher=None):
    """Relatório e avisos, como os passos da recolha completa."""
    from . import notify, report, stake_alerts
    if publisher is not None:
        publisher.resume()
    docs = pathlib.Path('docs')
    rep = report.build(docs / 'bets.csv' if docs.is_dir() else None, register=True)
    out = data_dir() / 'report.json'
    write_report(out, rep)
    if docs.is_dir():
        target = docs / 'report.json'
        temporary = target.with_suffix('.tmp')
        shutil.copyfile(out, temporary)
        temporary.replace(target)
    if publisher is not None:
        publisher.publish()
    try:
        notify.run_checked()
        stake_alerts.deliver(report.LAST.get('signals') or [])
    finally:
        if publisher is not None:
            publisher.publish()


async def watch(total=None, hard=None):
    from .publication import Publisher, PublicationError

    publisher = Publisher() if os.environ.get('NOTIFY_DURABLE') == 'git' else None
    if publisher is not None:
        try:
            publisher.resume()
        except PublicationError as exc:
            # Reads stay independent of publication. Every refresh retries the publication first and sends nothing
            # while it fails, so a pending transaction can never be overtaken by a notice.
            print('WATCH_PUBLICATION_PENDING', *error_fields(exc))
    client = reader.make_client()
    state = {'entity': None, 'proof': None}

    async def read():
        check_background_rpc_error(client)
        try:
            if not client.is_connected():
                await asyncio.wait_for(client.connect(), 30)
            if state['entity'] is None:
                state['entity'] = await asyncio.wait_for(client.get_entity(os.environ['TG_SCANGOAL'].strip()), 30)
            now = reader.iso(datetime.now(timezone.utc))
            proof = authorization_events.recovery_token() if FAST_RECENT > 0 else None
            rows, _, _ = await asyncio.wait_for(reader.fetch(client, state['entity'], FAST_RECENT, now), 45)
        except (ConnectionError, asyncio.CancelledError):
            if not asyncio.current_task().cancelling():
                check_background_rpc_error(client, definitive_only=False)
            raise
        now = reader.stamp_receipt(rows)
        added = append_versions(rows)
        path = data_dir() / 'state.json'
        try:
            st = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            st = {}
        if proof is not None:
            state['proof'] = proof
        latest = dict(st, last_run_utc=now, last_fast_read_utc=now)
        reader.write_collection_state(path, st, latest)
        print('WATCH_READ_OK read', len(rows), 'new_versions', added)
        return added

    problems = []
    async with diagnosed_session(client, 'WATCH', tolerate_disconnect_error=True):
        done = await rounds(read, lambda: refresh(publisher), problems=problems, total=total,
                            hard=HARD_SECONDS if hard is None else hard)
        check_background_rpc_error(client)
        if problems:
            print('WATCH_PROBLEMS', ' '.join(sorted(set(problems))))
            raise WatchStopped(done)
    authorization_events.recovered(state['proof'])
    return done


def main():
    start, code = time.monotonic(), 0
    left = budget()
    total, hard = limits(left)
    if left is not None:
        print('WATCH_BUDGET', int(left), 'total', total, 'hard', hard)
    if total < INTERVAL:
        print('WATCH_SKIPPED_NO_TIME')
    elif all(os.environ.get(k, '').strip() for k in ('TG_API_ID', 'TG_API_HASH', 'TG_SESSION', 'TG_SCANGOAL')):
        from . import brain
        brain.MEMORY = True        # P10: o relatório é refeito várias vezes neste processo; resultados iguais byte a byte
        memory = os.environ.get('GOAL_ROI_BRAIN_MEMORY', '').strip()
        if memory:
            brain.load_memory(memory)
        try:
            if left is None:       # sem hora de início: exatamente como antes
                run = watch()
            else:                  # uma leitura presa nunca leva o job além do prazo
                run = asyncio.wait_for(watch(total=total, hard=hard), max(total, hard) + END_MARGIN)
            print('WATCH_DONE reads', asyncio.run(run))
        except (Exception, asyncio.CancelledError) as exc:
            print('WATCH_FAILED', *error_fields(exc))
            code = FAILED_EXIT
        if memory:
            try:
                brain.save_memory(memory)
            except OSError as exc:
                print('BRAIN_MEMORY_NOT_SAVED', type(exc).__name__, file=sys.stderr)
    else:
        print('WATCH_NOT_CONFIGURED')
    time.sleep(max(0.0, total - (time.monotonic() - start)))   # a cadência fica igual, com ou sem leituras, dentro do prazo
    sys.exit(code)


if __name__ == '__main__':
    main()
