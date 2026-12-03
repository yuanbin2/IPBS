"""B-091: 本地↔服务器文章增量同步命令（核心在 services.blog_sync）。

用法：python manage.py blog_sync push|pull|watch [--interval 30]
"""

from django.core.management.base import BaseCommand

from apps.agent_api.services.blog_sync import pull_remote_changes, push_local_changes


class Command(BaseCommand):
    help = "Blog local<->server incremental sync (B-091)"

    def add_arguments(self, parser):
        parser.add_argument("direction", choices=["push", "pull", "watch"])
        parser.add_argument("--interval", type=int, default=30)

    def handle(self, *args, **options):
        direction = options["direction"]
        if direction == "push":
            self.stdout.write(push_local_changes())
        elif direction == "pull":
            self.stdout.write(pull_remote_changes())
        else:
            import time

            interval = options["interval"]
            self.stdout.write(self.style.NOTICE(f"watch: push+pull every {interval}s (Ctrl+C to stop)"))
            while True:
                try:
                    self.stdout.write(push_local_changes())
                    self.stdout.write(pull_remote_changes())
                except Exception as exc:
                    self.stdout.write(self.style.WARNING(f"sync error: {str(exc)[:200]}"))
                time.sleep(interval)
