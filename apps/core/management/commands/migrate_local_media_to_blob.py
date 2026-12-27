from pathlib import Path
import os

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from apps.core.models import DigitalProduct, LessonResource


class Command(BaseCommand):
    help = "Copie les fichiers existants de MEDIA_ROOT vers les stores Vercel Blob."

    def add_arguments(self, parser):
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Effectue réellement les transferts et met à jour les références en base.",
        )

    def handle(self, *args, **options):
        media_root = Path(settings.MEDIA_ROOT).resolve()
        execute = options["execute"]
        migrated = 0
        missing = 0
        candidates = 0
        previous_force_remote = os.environ.get("VERCEL_BLOB_FORCE_REMOTE")
        os.environ["VERCEL_BLOB_FORCE_REMOTE"] = "1"

        file_fields = (
            (DigitalProduct, "cover_image"),
            (DigitalProduct, "file"),
            (LessonResource, "file"),
        )
        try:
            for model, field_name in file_fields:
                for instance in model.objects.exclude(**{f"{field_name}__exact": ""}).iterator():
                    stored_file = getattr(instance, field_name)
                    if not stored_file.name:
                        continue

                    try:
                        local_path = (media_root / stored_file.name).resolve()
                        local_path.relative_to(media_root)
                    except (OSError, ValueError):
                        self.stderr.write(f"Chemin ignoré : {stored_file.name}")
                        missing += 1
                        continue

                    if not local_path.is_file():
                        continue

                    candidates += 1
                    if not execute:
                        self.stdout.write(f"À transférer : {stored_file.name}")
                        continue

                    try:
                        with local_path.open("rb") as source:
                            stored_file.save(local_path.name, File(source, name=local_path.name), save=True)
                    except Exception as error:
                        raise CommandError(
                            f"Échec du transfert de {stored_file.name} : {error}"
                        ) from error
                    migrated += 1
                    self.stdout.write(self.style.SUCCESS(f"Transféré : {stored_file.name}"))
        finally:
            if previous_force_remote is None:
                os.environ.pop("VERCEL_BLOB_FORCE_REMOTE", None)
            else:
                os.environ["VERCEL_BLOB_FORCE_REMOTE"] = previous_force_remote

        if execute:
            self.stdout.write(self.style.SUCCESS(f"Transfert terminé : {migrated} fichier(s)."))
        else:
            self.stdout.write(
                f"Aperçu : {candidates} fichier(s) à transférer, {missing} chemin(s) ignoré(s). "
                "Vérifie la base et l'environnement, puis ajoute --execute pour transférer."
            )
