from django.core.management.base import BaseCommand

from apps.arandu.services import sincronizar_atrasos


class Command(BaseCommand):
    help = 'Marca como ATRASADO todos os empréstimos ATIVO com data de devolução vencida.'

    def handle(self, *args, **options):
        atualizados = sincronizar_atrasos()
        self.stdout.write(
            self.style.SUCCESS(
                f'{atualizados} empréstimo(s) vencido(s) atualizado(s) para ATRASADO.'
            )
        )
