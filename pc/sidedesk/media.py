"""What is playing on Windows and play/pause/next/previous, using the same media controls as the keyboard media keys."""
import asyncio, threading

from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

PLAYING = 4   # GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING


class Media:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True, name='media').start()
        self.mgr = None

    def _run(self, coro, timeout=3):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    async def _session(self):
        if self.mgr is None:
            self.mgr = await Manager.request_async()
        return self.mgr.get_current_session()

    async def _now(self):
        s = await self._session()
        if s is None:
            return None
        p = await s.try_get_media_properties_async()
        info = s.get_playback_info()
        return {'title': p.title or '', 'artist': p.artist or p.album_artist or '',
                'playing': info is not None and int(info.playback_status) == PLAYING}

    def now(self):
        """{'title', 'artist', 'playing'} of the current session, or None if nothing is open."""
        try:
            return self._run(self._now())
        except Exception:
            self.mgr = None
            raise

    async def _do(self, what):
        s = await self._session()
        if s is None:
            return False
        f = {'playpause': s.try_toggle_play_pause_async, 'next': s.try_skip_next_async,
             'prev': s.try_skip_previous_async}[what]
        return bool(await f())

    def do(self, what):
        return self._run(self._do(what))


if __name__ == '__main__':
    print(Media().now())
