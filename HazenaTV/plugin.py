# -*- coding: utf-8 -*-
"""Házená.TV client for Enigma2."""
from __future__ import print_function

import json
from os.path import dirname, join
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.MenuList import MenuList
from Components.config import config, configfile, ConfigSubsection, ConfigText, ConfigPassword, getConfigListEntry
from Plugins.Plugin import PluginDescriptor
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from enigma import eServiceReference, ePythonMessagePump

try:
    from Screens.MoviePlayer import MoviePlayer
except ImportError:
    from Screens.InfoBar import MoviePlayer


API = 'https://api.livearenasports.com/'
SITE_CONFIG_URL = API + 'site/config?host-name=www.hazena.tv'
USER_AGENT = 'Mozilla/5.0 (X11; Linux; Enigma2) AppleWebKit/537.36 Chrome/120 Safari/537.36'

config.plugins.hazenatv = ConfigSubsection()
config.plugins.hazenatv.username = ConfigText(default='', fixed_size=False)
config.plugins.hazenatv.password = ConfigPassword(default='', fixed_size=False)


def _request(url, method='GET', data=None, token=None, site_id=None):
    headers = {'User-Agent': USER_AGENT, 'Accept': 'application/json'}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if site_id:
        headers['site-id'] = site_id
    body = json.dumps(data).encode('utf-8') if data is not None else None
    req = Request(url, data=body, headers=headers)
    if method != 'GET':
        req.get_method = lambda: method
    try:
        response = urlopen(req, timeout=25)
        try:
            raw = response.read().decode('utf-8', 'replace')
        finally:
            response.close()
    except HTTPError as exc:
        try:
            details = exc.read().decode('utf-8', 'replace')
        except Exception:
            details = ''
        reason = _server_error(details)
        if exc.code in (401, 403):
            raise RuntimeError(reason or 'Přihlášení se nezdařilo. Zkontrolujte e-mail a heslo.')
        route = urlsplit(url).path or '/'
        request_id = (exc.headers.get('x-request-id') or exc.headers.get('x-correlation-id')
                      or exc.headers.get('traceparent')) if exc.headers else None
        detail = ': ' + reason if reason else ': prázdná odpověď'
        if request_id:
            detail += ' (ID požadavku %s)' % request_id
        raise RuntimeError('Házená.TV API %s vrátilo HTTP %s%s' %
                           (route, exc.code, detail))
    except (URLError, IOError) as exc:
        raise RuntimeError('Házená.TV není dostupná: %s' % exc)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError:
        raise RuntimeError('Server Házená.TV vrátil neplatnou odpověď.')


def _server_error(details):
    if not details:
        return ''
    try:
        payload = json.loads(details)
    except ValueError:
        return details.strip()[:500]
    if isinstance(payload, dict):
        for key in ('message', 'error_description', 'error', 'detail', 'reason'):
            value = payload.get(key)
            if isinstance(value, list):
                value = '; '.join(str(item) for item in value)
            if isinstance(value, dict):
                value = value.get('message') or value.get('code') or str(value)
            if value:
                return str(value)[:500]
    return json.dumps(payload, ensure_ascii=False)[:500]


def _site_id():
    config_data = _request(SITE_CONFIG_URL)
    site_id = config_data.get('siteId')
    if not site_id:
        raise RuntimeError('Nepodařilo se načíst konfiguraci webu Házená.TV.')
    return site_id


def _login(username, password, site_id):
    # Match the official web client: site id is sent as a header, not a query
    # parameter. Some API gateways reject the extra query parameter with 400.
    result = _request(API + 'user/login',
                      'POST', {'userName': username, 'password': password}, site_id=site_id)
    if isinstance(result, dict) and isinstance(result.get('data'), dict):
        result = result['data']
    token = result.get('accessToken') or result.get('token') or result.get('access_token')
    if not token:
        message = result.get('message') or result.get('error')
        raise RuntimeError(message or 'Přihlášení se nezdařilo. Ověřte své přihlašovací údaje.')
    return token


def _catalog(token, site_id, category='all'):
    now_text = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
    common = {'page-size': 100, 'sort-column': 'start', 'sort-order': 'Descending',
              'filter-type': 'PS', 'hide-cancelled': 'true'}
    def load(extra, section):
        rows, seen, page = [], set(), 0
        while True:
            params = dict(common, **extra)
            params['page-index'] = page
            batch = _request(API + 'broadcast/?' + urlencode(params), token=token, site_id=site_id)
            if not isinstance(batch, list):
                raise RuntimeError('Server nevratil seznam zapasu.')
            if not batch:
                return rows
            added = 0
            for item in batch:
                if not isinstance(item, dict) or not item.get('id'):
                    raise RuntimeError('Neplatny zaznam v katalogu.')
                if item['id'] not in seen:
                    seen.add(item['id'])
                    item['_catalogSection'] = section
                    rows.append(item)
                    added += 1
            if not added:
                raise RuntimeError('Server opakuje stranku katalogu. Zkuste obnoveni seznamu.')
            page += 1
    if category == 'future':
        return load({'start-from': now_text, 'sort-order': 'Ascending'}, 'PLÁNOVÁNO')
    live = load({'live': 'true'}, 'ŽIVĚ')
    if category == 'live':
        return live
    # A missing live flag is common for new broadcasts: filtering live=false
    # silently drops them. Use start dates for the complete web catalog.
    past = load({'start-to': now_text}, 'ZÁZNAM')
    future = load({'start-from': now_text, 'sort-order': 'Ascending'}, 'PLÁNOVÁNO') if category == 'all' else []
    live_ids = {item['id'] for item in live}
    now = datetime.now(timezone.utc)
    for item in past:
        try:
            end = datetime.fromisoformat(item.get('end', '').replace('Z', '+00:00'))
            if end > now and item['id'] not in live_ids:
                item['_catalogSection'] = 'PROBÍHÁ / ČEKÁ SE'
        except (ValueError, TypeError):
            pass
    seen = set()
    result = []
    for item in live + past + future:
        if item['id'] not in seen:
            seen.add(item['id'])
            result.append(item)
    return result


def _title(broadcast):
    def team_name(team):
        if isinstance(team, str):
            return team.strip()
        if not isinstance(team, dict):
            return ''
        for key in ('teamName', 'name', 'displayName', 'shortName', 'title'):
            value = team.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        for key in ('team', 'club', 'organization', 'group'):
            value = team_name(team.get(key))
            if value:
                return value
        return ''

    home = team_name(broadcast.get('homeTeam') or broadcast.get('teamHome') or broadcast.get('home'))
    away = team_name(broadcast.get('awayTeam') or broadcast.get('teamAway') or broadcast.get('away'))
    if not home or not away:
        match = broadcast.get('match') or broadcast.get('game') or {}
        home = home or team_name(match.get('homeTeam') or match.get('teamHome') or match.get('home'))
        away = away or team_name(match.get('awayTeam') or match.get('teamAway') or match.get('away'))
    if home and away:
        name = '%s - %s' % (home, away)
    else:
        teams = broadcast.get('teams') or []
        names = [team_name(team) for team in teams]
        names = [value for value in names if value]
        if len(names) >= 2:
            name = ' - '.join(names[:2])
        else:
            name = (broadcast.get('title') or broadcast.get('name') or
                    broadcast.get('description') or 'Házená – zápas')

    start = broadcast.get('start') or broadcast.get('startTime')
    if start:
        try:
            moment = datetime.fromisoformat(start.replace('Z', '+00:00'))
            try:
                from zoneinfo import ZoneInfo
                moment = moment.astimezone(ZoneInfo('Europe/Prague'))
            except Exception:
                moment = moment.astimezone()
            section = broadcast.get('_catalogSection')
            prefix = '[' + section + '] ' if section else ''
            return '%s%s  |  %s' % (prefix, moment.strftime('%d.%m. %H:%M'), name)
        except Exception:
            pass
    return name


def _play_url(broadcast, token, site_id):
    ident = broadcast.get('id')
    if not ident:
        raise RuntimeError('Chybi identifikator zapasu.')
    result = _request(API + 'broadcast/' + quote(str(ident), safe='') + '/video',
                      token=token, site_id=site_id)
    if not isinstance(result, dict):
        raise RuntimeError('Server nevratil informace o videu.')
    status = result.get('status')
    if status != 'OK':
        messages = {'NO_ACCESS': 'Ucet nema pristup k tomuto zapasu.',
                    'NOT_AUTHORIZED': 'Video vyzaduje dalsi opravneni.',
                    'NOT_FOUND': 'Zaznam tohoto zapasu neni k dispozici.'}
        raise RuntimeError(messages.get(status, 'Video neni dostupne (stav %s).' % status))
    videos = [v for v in result.get('videos', []) if isinstance(v, dict)
              and isinstance(v.get('url'), str) and v['url'].startswith(('https://', 'http://'))]
    supported = [v for v in videos if v.get('videoFormat') != 'DASH'
                 and 'dash' not in (v.get('mimeType') or '').lower()
                 and '.mpd' not in v['url'].lower()]
    if not supported:
        raise RuntimeError('Server nenabidl podporovany HLS/MP4 stream.')
    supported.sort(key=lambda v: 0 if '.m3u8' in v['url'].lower() else 1)
    return supported[0]['url']


class LoginScreen(Screen, ConfigListScreen):
    skin = """<screen name="HazenaLogin" position="center,center" size="900,460" title="Házená.TV – přihlášení">
        <widget name="instruction" position="35,10" size="830,30" font="Regular;20" />
        <widget name="config" position="35,45" size="830,250" scrollbarMode="showOnDemand" />
        <eLabel position="35,350" size="18,18" backgroundColor="#e65359" /><widget name="key_red" position="65,340" size="200,40" font="Regular;22" />
        <eLabel position="635,350" size="18,18" backgroundColor="#42c879" /><widget name="key_green" position="665,340" size="200,40" font="Regular;22" />
        <widget name="help" position="35,395" size="830,40" font="Regular;18" />
    </screen>"""

    def __init__(self, session):
        Screen.__init__(self, session)
        entries = [getConfigListEntry('E-mail / uživatelské jméno', config.plugins.hazenatv.username),
                   getConfigListEntry('Heslo', config.plugins.hazenatv.password)]
        ConfigListScreen.__init__(self, entries, session=session)
        self['instruction'] = Label('Vyplňte údaje a potvrďte tlačítkem Přihlásit.')
        self['key_red'] = Label('Zrušit')
        self['key_green'] = Label('Přihlásit')
        self['help'] = Label('E-mail a heslo se uloží do konfigurace přijímače.')
        self['actions'] = ActionMap(['OkCancelActions', 'ColorActions'],
            {'cancel': self.cancel, 'red': self.cancel, 'green': self.login}, -1)

    def cancel(self):
        self.close(False)

    def login(self):
        username = config.plugins.hazenatv.username.value.strip()
        password = config.plugins.hazenatv.password.value
        if not username or not password:
            self.session.open(MessageBox, 'Zadejte e-mail/uživatelské jméno a heslo.',
                              type=MessageBox.TYPE_ERROR, timeout=5)
            return
        try:
            config.plugins.hazenatv.username.save()
            config.plugins.hazenatv.password.save()
            configfile.save()
        except Exception as exc:
            self.session.open(MessageBox, 'Údaje se nepodařilo uložit: %s' % exc,
                              type=MessageBox.TYPE_ERROR, timeout=8)
            return
        self.close((username, password))


class CoffeeScreen(Screen):
    skin = """<screen name="HazenaCoffee" position="center,center" size="1120,620" title="Házená.TV – podpora vývoje" backgroundColor="#101722">
        <eLabel position="0,0" size="1120,4" backgroundColor="#42c879" />
        <eLabel text="Pozvete mě na kávu?" position="32,28" size="590,50" font="Regular;32" foregroundColor="#ffffff" backgroundColor="#101722" />
        <widget name="message" position="32,100" size="570,180" font="Regular;25" foregroundColor="#d4e0ee" backgroundColor="#101722" />
        <eLabel text="Dobrovolný příspěvek" position="32,308" size="570,32" font="Regular;22" foregroundColor="#a6b7ca" backgroundColor="#101722" />
        <eLabel text="50 Kč" position="32,348" size="570,60" font="Regular;42" foregroundColor="#42c879" backgroundColor="#101722" />
        <widget name="account" position="32,430" size="570,100" font="Regular;21" foregroundColor="#d4e0ee" backgroundColor="#101722" />
        <widget name="qr" position="660,92" size="420,420" alphatest="off" />
        <eLabel text="Načtěte v aplikaci své banky" position="640,527" size="460,32" font="Regular;22" halign="center" foregroundColor="#a6b7ca" backgroundColor="#101722" />
        <eLabel text="OK / EXIT  Zpět" position="32,575" size="570,30" font="Regular;20" foregroundColor="#8fa5bc" backgroundColor="#101722" />
    </screen>"""

    def __init__(self, session):
        Screen.__init__(self, session)
        self['message'] = Label('Baví vás házená s tímto pluginem?\nPokud vám dělá radost, můžete mě\npozvat na kávu a podpořit další vývoj.\n\nDěkuji za každou podporu!')
        self['account'] = Label('Účet: 670100-2205899258/6210\nZpráva: Příspěvek na plugin Házená.TV')
        self['qr'] = Pixmap()
        self['actions'] = ActionMap(['OkCancelActions'], {'ok': self.close, 'cancel': self.close}, -10)
        self.onLayoutFinish.append(self.load_qr)

    def load_qr(self):
        self['qr'].instance.setPixmapFromFile(join(dirname(__file__), 'coffee-qr.png'))


class HazenaPlayer(MoviePlayer):
    """Return to the match list consistently, independent of global EXIT settings."""
    def __init__(self, session, service):
        previous = session.nav.getCurrentlyPlayingServiceOrGroup()
        MoviePlayer.__init__(self, session, service, lastservice=previous, fromMovieSelection=False)
        self.skinName = 'MoviePlayer'
        self['hazena_exit'] = ActionMap(['OkCancelActions', 'MoviePlayerActions'], {
            'cancel': self.exit_stream,
            'leavePlayer': self.exit_stream,
            'leavePlayerOnExit': self.exit_stream,
        }, -10)

    def exit_stream(self):
        self.close()

    def leavePlayer(self):
        self.exit_stream()

    def leavePlayerOnExit(self):
        self.exit_stream()


class StreamListScreen(Screen):
    skin = """<screen name="HazenaStreams" position="center,center" size="1120,620" title="Házená.TV" backgroundColor="#101722">
        <eLabel position="0,0" size="1120,4" backgroundColor="#2689cc" />
        <widget name="heading" position="28,22" size="780,42" font="Regular;30" foregroundColor="#ffffff" backgroundColor="#101722" />
        <widget name="count" position="830,28" size="260,32" font="Regular;22" halign="right" foregroundColor="#a6b7ca" backgroundColor="#101722" />
        <widget name="status" position="28,70" size="1060,30" font="Regular;20" foregroundColor="#a6b7ca" backgroundColor="#101722" />
        <widget name="list" position="28,112" size="1064,350" font="Regular;23" itemHeight="35" scrollbarMode="showOnDemand" backgroundColor="#172232" foregroundColor="#eef3fa" backgroundColorSelected="#245b88" foregroundColorSelected="#ffffff" />
        <eLabel position="28,478" size="1064,1" backgroundColor="#344154" />
        <widget name="detail" position="28,491" size="1064,28" font="Regular;20" foregroundColor="#c4d4e5" backgroundColor="#101722" />
        <eLabel position="28,541" size="18,18" backgroundColor="#e65359" />
        <widget name="key_red" position="56,535" size="180,32" font="Regular;22" foregroundColor="#ffffff" backgroundColor="#101722" />
        <eLabel position="265,541" size="18,18" backgroundColor="#42c879" />
        <widget name="key_green" position="293,535" size="180,32" font="Regular;22" foregroundColor="#ffffff" backgroundColor="#101722" />
        <eLabel position="502,541" size="18,18" backgroundColor="#f2c94c" />
        <widget name="key_yellow" position="530,535" size="180,32" font="Regular;22" foregroundColor="#ffffff" backgroundColor="#101722" />
        <eLabel position="739,541" size="18,18" backgroundColor="#459ce8" />
        <widget name="key_blue" position="767,535" size="295,32" font="Regular;22" foregroundColor="#ffffff" backgroundColor="#101722" />
        <eLabel text="OK  Přehrát     MENU  Obnovit     INFO  Na kávu     EXIT  Zpět" position="28,582" size="1064,26" font="Regular;18" foregroundColor="#8fa5bc" backgroundColor="#101722" />
    </screen>"""

    def __init__(self, session, username, password):
        Screen.__init__(self, session)
        self.username, self.password = username, password
        self.token = None
        self.site_id = None
        self.broadcasts = []
        self.category = 'live'
        self._busy = None
        self._worker_result = None
        self._closed = False
        self._message_pump = ePythonMessagePump()
        self._message_pump.recv_msg.get().append(self._worker_finished)
        self['list'] = MenuList([])
        self['list'].onSelectionChanged.append(self.selection_changed)
        self['heading'] = Label('Právě živě')
        self['count'] = Label('')
        self['detail'] = Label('')
        self['key_red'] = Label('Účet')
        self['key_green'] = Label('Živě')
        self['key_yellow'] = Label('Archiv')
        self['key_blue'] = Label('Plánované')
        self['status'] = Label('Přihlašuji se a načítám streamy…')
        self['actions'] = ActionMap(['OkCancelActions', 'MenuActions', 'ColorActions', 'DirectionActions', 'InfoActions'],
            {'info': self.show_coffee, 'up': self['list'].up, 'down': self['list'].down, 'left': self['list'].pageUp, 'right': self['list'].pageDown, 'ok': self.play, 'cancel': self.close, 'menu': self.refresh, 'red': self.settings, 'green': lambda: self.change_category('live'), 'yellow': lambda: self.change_category('past'), 'blue': lambda: self.change_category('future')}, -1)
        self.onFirstExecBegin.append(self.refresh)
        self.onClose.append(self._screen_closed)

    def show_coffee(self):
        self.session.open(CoffeeScreen)

    def refresh(self):
        if self._busy:
            return
        self['status'].setText('Načítám zápasy…')
        self['count'].setText('…')
        self._run_worker('refresh', self._load_catalog)

    def change_category(self, category):
        if self._busy:
            return
        self.category = category
        self.refresh()

    def catalog_status(self):
        names = {'live': 'Právě živě', 'past': 'Archiv zápasů', 'future': 'Plánované přenosy'}
        self.setTitle('Házená.TV')
        self['heading'].setText(names[self.category])
        self['count'].setText('%d zápasů' % len(self.broadcasts))
        messages = {'live': 'Aktuálně vysílané zápasy · MENU obnoví nabídku',
                    'past': 'Odehrané zápasy · od nejnovějších',
                    'future': 'Nadcházející zápasy · od nejbližších'}
        self['status'].setText(messages[self.category])
        for key, category, text in [('green', 'live', 'Živě'), ('yellow', 'past', 'Archiv'), ('blue', 'future', 'Plánované')]:
            self['key_' + key].setText(('› ' if self.category == category else '') + text)
        self.selection_changed()

    def selection_changed(self):
        index = self['list'].getSelectionIndex()
        if index is None or index < 0 or index >= len(self.broadcasts):
            self['detail'].setText('')
            return
        item = self.broadcasts[index]
        competition = item.get('competition') or {}
        name = competition.get('name', '') if isinstance(competition, dict) else ''
        self['detail'].setText('%d / %d%s' % (index + 1, len(self.broadcasts), '  ·  ' + name if name else ''))

    def settings(self):
        if self._busy:
            return
        def changed(result):
            if result:
                self.username, self.password = result
                self.refresh()
        self.session.openWithCallback(changed, LoginScreen)

    def _load_catalog(self):
        site_id = _site_id()
        try:
            token = _login(self.username, self.password, site_id)
        except Exception as exc:
            raise RuntimeError('Přihlášení selhalo: %s' % exc)
        try:
            broadcasts = _catalog(token, site_id, self.category)
        except Exception as exc:
            raise RuntimeError('Přihlášení proběhlo, ale seznam zápasů se nepodařilo načíst: %s' % exc)
        return site_id, token, broadcasts

    def _run_worker(self, action, function, *args):
        self._busy = action

        def work():
            try:
                result = function(*args)
                error = None
            except Exception as exc:
                result, error = None, str(exc)
            self._worker_result = (action, result, error)
            self._message_pump.send(0)

        threading.Thread(target=work, name='HazenaTV-' + action, daemon=True).start()

    def _worker_finished(self, *args):
        if self._closed or not self._worker_result:
            return
        action, result, error = self._worker_result
        self._worker_result = None
        self._busy = None
        if error:
            self['status'].setText('Požadavek se nepodařilo dokončit.')
            self.session.open(MessageBox, error, type=MessageBox.TYPE_ERROR, timeout=8)
            return
        if action == 'refresh':
            self.site_id, self.token, self.broadcasts = result
            self['list'].setList([_title(dict(item, _catalogSection='')) for item in self.broadcasts])
            self.catalog_status()
            if self.broadcasts:
                self.catalog_status()
            else:
                self['status'].setText('V této kategorii teď nejsou žádné zápasy. Vyberte jinou kategorii nebo obnovte nabídku.')
        elif action == 'play':
            playback_url = result
            ref = eServiceReference(4097, 0, playback_url)
            ref.setName(self._playing_title)
            self.catalog_status()
            self.session.open(HazenaPlayer, ref)

    def _screen_closed(self):
        self._closed = True

    def play(self):
        index = self['list'].getSelectionIndex()
        if index is None or index >= len(self.broadcasts):
            return
        if self._busy:
            return
        broadcast = self.broadcasts[index]
        self._playing_title = _title(broadcast)
        self['status'].setText('Připravuji přehrávání…')
        def prepare():
            # Obtain fresh authorization before each playback, even after a long film.
            self.token = _login(self.username, self.password, self.site_id)
            return _play_url(broadcast, self.token, self.site_id)
        self._run_worker('play', prepare)


def main(session, **kwargs):
    def after_login(result):
        if result:
            session.open(StreamListScreen, result[0], result[1])

    username = config.plugins.hazenatv.username.value.strip()
    password = config.plugins.hazenatv.password.value
    if username and password:
        session.open(StreamListScreen, username, password)
    else:
        session.openWithCallback(after_login, LoginScreen)


def Plugins(**kwargs):
    return [PluginDescriptor(name='Házená.TV', description='Živé přenosy, plánované zápasy a archiv · 0.8',
                             where=PluginDescriptor.WHERE_PLUGINMENU, fnc=main)]
