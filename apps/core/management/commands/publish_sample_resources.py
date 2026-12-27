from html import escape
from textwrap import wrap

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from apps.core.models import DigitalProduct


RESOURCES = [
    {
        "title": "Checklist de mise en ligne d’un site web",
        "slug": "checklist-mise-en-ligne-site-web",
        "product_type": DigitalProduct.ProductType.RESOURCE,
        "category": "development",
        "short_description": "Une liste de contrôle pratique pour vérifier un site avant et après sa publication.",
        "description": "Une checklist opérationnelle pour préparer une mise en ligne, limiter les erreurs fréquentes et organiser les vérifications après publication.",
        "content": """# Checklist de mise en ligne d’un site web

## Avant la publication
- Vérifier les liens, menus, formulaires et pages 404.
- Relire les titres, textes, coordonnées et mentions légales.
- Tester les affichages mobile, tablette et ordinateur.
- Compresser les images et renseigner leurs textes alternatifs.
- Vérifier les pages de contact, confidentialité et conditions d’utilisation.
- Confirmer le nom de domaine, le certificat HTTPS et les redirections.

## Le jour de la mise en ligne
- Sauvegarder la base de données et les fichiers.
- Déployer les fichiers et appliquer les migrations prévues.
- Vérifier la page d’accueil, la connexion et les formulaires importants.
- Tester le site depuis un appareil mobile et une connexion différente.

## Après publication
- Contrôler les erreurs serveur et les liens cassés.
- Vérifier l’indexation et le titre affiché dans les moteurs de recherche.
- Planifier les sauvegardes et noter la procédure de restauration.

Date de vérification : __________    Responsable : __________
""",
    },
    {
        "title": "Pack de prompts IA pour les tâches quotidiennes",
        "slug": "pack-prompts-ia-taches-quotidiennes",
        "product_type": DigitalProduct.ProductType.PACK,
        "category": "ai",
        "short_description": "Des modèles de prompts à adapter pour rédiger, résumer, organiser et vérifier son travail.",
        "description": "Un pack de prompts réutilisables accompagné d’une méthode simple : préciser le contexte, le résultat attendu, les contraintes et le format de réponse.",
        "content": """# Pack de prompts IA pour les tâches quotidiennes

## 1. Rédiger un premier brouillon
Contexte : [décrire la situation]. Public : [destinataires]. Objectif : [résultat]. Rédige un brouillon de [type de texte] en [ton]. Longueur maximale : [nombre]. Signale les informations qui te manquent au lieu de les inventer.

## 2. Résumer un document
Résume le texte ci-dessous en distinguant les faits, les décisions et les actions à mener. Termine par les points qui restent à confirmer. Texte : [coller le texte].

## 3. Préparer une réunion
À partir de cet objectif [objectif] et de cette durée [durée], propose un ordre du jour avec le temps par sujet, les décisions attendues et les documents à préparer.

## 4. Améliorer un texte
Améliore la clarté et la grammaire sans changer le sens. Liste ensuite les changements importants et les passages ambigus. Texte : [coller le texte].

## Vérification avant usage
- Retirer les données personnelles et confidentielles.
- Vérifier les chiffres, les références et les faits importants.
- Relire le résultat avant de le partager.
""",
    },
    {
        "title": "Checklist cybersécurité pour petite entreprise",
        "slug": "checklist-cybersecurite-petite-entreprise",
        "product_type": DigitalProduct.ProductType.RESOURCE,
        "category": "cybersecurity",
        "short_description": "Les vérifications essentielles pour mieux protéger les comptes, appareils et données d’une petite équipe.",
        "description": "Un aide-mémoire pour démarrer une démarche de sécurité numérique : comptes, sauvegardes, mises à jour, accès et réaction aux incidents.",
        "content": """# Checklist cybersécurité pour petite entreprise

## Comptes et accès
- Activer l’authentification multifacteur sur les comptes sensibles.
- Utiliser un mot de passe unique pour chaque service.
- Retirer rapidement les accès des personnes qui quittent l’équipe.
- Limiter les droits d’administration aux personnes qui en ont besoin.

## Appareils et données
- Activer les mises à jour automatiques lorsque c’est possible.
- Verrouiller les appareils et chiffrer les ordinateurs portables.
- Sauvegarder les données importantes selon un calendrier défini.
- Tester régulièrement la restauration d’une sauvegarde.

## Réaction à un incident
- Noter les contacts internes et prestataires à prévenir.
- Isoler un appareil suspect du réseau sans effacer ses données.
- Consigner l’heure, les symptômes et les actions déjà réalisées.
- Faire vérifier l’incident par une personne compétente.

Cette checklist est un point de départ, pas un audit de sécurité.
""",
    },
    {
        "title": "Canevas de suivi des indicateurs Data",
        "slug": "canevas-suivi-indicateurs-data",
        "product_type": DigitalProduct.ProductType.TEMPLATE,
        "category": "data",
        "short_description": "Un canevas pour définir un indicateur, sa source, sa fréquence et la décision qu’il doit éclairer.",
        "description": "Un modèle texte simple pour cadrer des indicateurs avant de construire un tableau de bord et éviter les métriques sans usage clair.",
        "content": """# Canevas de suivi des indicateurs Data

Copiez cette fiche pour chaque indicateur.

## Fiche indicateur
- Nom de l’indicateur :
- Question métier à laquelle il répond :
- Définition exacte :
- Formule de calcul :
- Source des données :
- Période et fréquence de mise à jour :
- Responsable de la donnée :
- Valeur de référence :
- Seuil d’alerte :
- Décision possible selon le résultat :

## Contrôles qualité
- La période comparée est-elle cohérente ?
- Les données manquantes sont-elles identifiées ?
- Le calcul peut-il être reproduit par une autre personne ?
- L’indicateur aide-t-il à prendre une décision concrète ?

## Revue mensuelle
Résultat observé : __________
Écart expliqué par : __________
Action décidée : __________
Responsable et échéance : __________
""",
    },
    {
        "title": "Brief créatif prêt à remplir",
        "slug": "brief-creatif-pret-a-remplir",
        "product_type": DigitalProduct.ProductType.TEMPLATE,
        "category": "design",
        "short_description": "Un modèle de brief pour cadrer un projet graphique avant de commencer la création.",
        "description": "Ce brief aide le client et le créatif à clarifier le besoin, le public, les livrables, les contraintes et les critères de validation.",
        "content": """# Brief créatif prêt à remplir

## Le projet
- Nom du projet :
- Personne de contact :
- Contexte et besoin :
- Résultat attendu :

## Le public
- À qui s’adresse le support ?
- Quel problème ou besoin doit-il traiter ?
- Quelle action le public doit-il effectuer ?

## La création
- Supports et formats demandés :
- Textes, logos et images disponibles :
- Style souhaité et références :
- Éléments à éviter :
- Contraintes techniques ou d’impression :

## Organisation
- Livrables finaux :
- Date de première proposition :
- Nombre de cycles de retours :
- Personne qui valide :
- Critères de réussite :
""",
    },
    {
        "title": "Calendrier éditorial à compléter sur 30 jours",
        "slug": "calendrier-editorial-30-jours",
        "product_type": DigitalProduct.ProductType.TEMPLATE,
        "category": "marketing",
        "short_description": "Une trame de planification pour organiser quatre semaines de contenus autour d’un objectif.",
        "description": "Un calendrier éditorial réutilisable pour planifier les sujets, formats, canaux, appels à l’action et résultats à suivre.",
        "content": """# Calendrier éditorial à compléter sur 30 jours

## Objectif du mois
- Objectif principal :
- Public visé :
- Offre ou sujet à mettre en avant :
- Indicateur de réussite :

## Semaine 1 — Expliquer
1. Présenter le problème du public.
2. Partager une définition ou un repère utile.
3. Répondre à une question fréquente.

## Semaine 2 — Démontrer
4. Montrer une méthode étape par étape.
5. Présenter un exemple ou une étude de cas.
6. Partager une erreur fréquente et sa correction.

## Semaine 3 — Échanger
7. Publier un sondage ou une question.
8. Partager un retour d’expérience.
9. Répondre aux commentaires sous forme de contenu.

## Semaine 4 — Convertir et apprendre
10. Présenter une offre avec ses bénéfices concrets.
11. Partager un témoignage vérifiable.
12. Faire le bilan des contenus et choisir la suite.

Pour chaque publication, noter : date, canal, format, appel à l’action et résultat.
""",
    },
    {
        "title": "Organisateur hebdomadaire de travail",
        "slug": "organisateur-hebdomadaire-travail",
        "product_type": DigitalProduct.ProductType.TEMPLATE,
        "category": "office",
        "short_description": "Une fiche simple pour choisir ses priorités et organiser sa semaine sans multiplier les listes.",
        "description": "Un organisateur hebdomadaire en texte brut à imprimer ou copier dans votre outil de notes favori.",
        "content": """# Organisateur hebdomadaire de travail

Semaine du : __________ au : __________

## Les trois résultats importants
1. __________________________________
2. __________________________________
3. __________________________________

## Plan de la semaine
| Jour | Priorité principale | Rendez-vous / contraintes | À préparer |
|---|---|---|---|
| Lundi | | | |
| Mardi | | | |
| Mercredi | | | |
| Jeudi | | | |
| Vendredi | | | |

## À déléguer ou reporter
- À déléguer :
- À reporter avec une nouvelle échéance :
- À supprimer car ce n’est plus nécessaire :

## Bilan du vendredi
- Ce qui a avancé :
- Ce qui bloque encore :
- Première priorité de la semaine prochaine :
""",
    },
    {
        "title": "Mini-canevas de modèle économique",
        "slug": "mini-canevas-modele-economique",
        "product_type": DigitalProduct.ProductType.TEMPLATE,
        "category": "business",
        "short_description": "Un canevas guidé pour clarifier un client, un problème, une proposition de valeur et les revenus possibles.",
        "description": "Une première trame pour structurer une idée d’activité et repérer les hypothèses à vérifier auprès de vrais clients.",
        "content": """# Mini-canevas de modèle économique

## Client et problème
- Qui rencontre le problème ?
- Dans quelle situation ?
- Comment le résout-il aujourd’hui ?

## Proposition de valeur
- Quel résultat concret proposez-vous ?
- Pourquoi votre solution est-elle différente ou plus simple ?
- Quelle preuve pouvez-vous montrer ?

## Offre et accès au client
- Produit ou service proposé :
- Canal pour atteindre les clients :
- Étape qui transforme l’intérêt en achat :

## Économie
- Qui paie et pour quoi ?
- Prix ou mode de tarification envisagé :
- Principaux coûts :
- Ressources ou partenaires indispensables :

## Hypothèses à tester cette semaine
1. Hypothèse : __________  Test : __________  Résultat : __________
2. Hypothèse : __________  Test : __________  Résultat : __________
""",
    },
    {
        "title": "Kit de suivi de projet en une page",
        "slug": "kit-suivi-projet-une-page",
        "product_type": DigitalProduct.ProductType.TEMPLATE,
        "category": "project_management",
        "short_description": "Un tableau de pilotage léger pour suivre objectifs, tâches, risques, décisions et prochaines étapes.",
        "description": "Un support de suivi d’une page, adapté aux petits projets qui ont besoin de clarté sans outil complexe.",
        "content": """# Kit de suivi de projet en une page

## Résultat attendu
- Objectif :
- Livrable final :
- Responsable :
- Échéance :

## État des tâches
| Tâche | Responsable | Échéance | État | Prochaine action |
|---|---|---|---|---|
| | | | À faire / En cours / Terminé | |
| | | | À faire / En cours / Terminé | |
| | | | À faire / En cours / Terminé | |

## Risques et dépendances
- Risque : __________  Réponse : __________  Responsable : __________
- Dépendance : __________  Date attendue : __________

## Décisions prises
- Décision : __________  Date : __________  Décideur : __________

## Prochaine revue
Date : __________  Participants : __________  Point à préparer : __________
""",
    },
    {
        "title": "Kit de candidature et préparation d’entretien",
        "slug": "kit-candidature-preparation-entretien",
        "product_type": DigitalProduct.ProductType.PACK,
        "category": "professional",
        "short_description": "Des trames pour adapter son CV, préparer des exemples professionnels et faire le suivi de ses candidatures.",
        "description": "Un kit pratique de recherche d’emploi : grille d’adaptation du CV, préparation d’entretien et tableau de suivi des candidatures.",
        "content": """# Kit de candidature et préparation d’entretien

## Adapter son CV à une offre
- Compétence demandée : __________  Exemple vérifiable : __________
- Responsabilité demandée : __________  Résultat obtenu : __________
- Mot-clé de l’offre à reprendre fidèlement : __________
- Information à déplacer ou préciser dans le CV : __________

## Préparer des exemples d’entretien
Pour chaque exemple, noter la Situation, la Tâche, les Actions menées et le Résultat.
1. Un problème résolu :
2. Une collaboration réussie :
3. Une difficulté ou un apprentissage :

## Questions à poser à l’employeur
- Quelles sont les priorités du poste pendant les trois premiers mois ?
- Avec quelles personnes ou équipes vais-je travailler ?
- Comment le succès dans ce poste sera-t-il évalué ?

## Suivi des candidatures
| Entreprise | Poste | Date | Contact | Prochaine action |
|---|---|---|---|---|
| | | | | |
| | | | | |
""",
    },
]


CATEGORY_LABELS = {
    "development": "INFORMATIQUE & DEVELOPPEMENT",
    "ai": "INTELLIGENCE ARTIFICIELLE",
    "cybersecurity": "RESEAUX & CYBERSECURITE",
    "data": "DATA & ANALYSE",
    "design": "DESIGN & CREATION",
    "marketing": "MARKETING & COMMUNICATION",
    "office": "BUREAUTIQUE & PRODUCTIVITE",
    "business": "BUSINESS & ENTREPRENEURIAT",
    "project_management": "GESTION DE PROJETS",
    "professional": "DEVELOPPEMENT PROFESSIONNEL",
}

CATEGORY_ACCENTS = {
    "development": "#42B7F5", "ai": "#A78BFA", "cybersecurity": "#39D6D0",
    "data": "#58C7FF", "design": "#FF8AA8", "marketing": "#FFB454",
    "office": "#68D391", "business": "#F6C453", "project_management": "#7DA8FF",
    "professional": "#E78BFF",
}


def build_cover_svg(resource):
    title_lines = wrap(resource["title"], width=23, break_long_words=False)[:4]
    tspans = "".join(
        f'<tspan x="74" dy="{0 if index == 0 else 66}">{escape(line)}</tspan>'
        for index, line in enumerate(title_lines)
    )
    accent = CATEGORY_ACCENTS[resource["category"]]
    category = escape(CATEGORY_LABELS[resource["category"]])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="800" height="1000" viewBox="0 0 800 1000">
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#10263b"/><stop offset="1" stop-color="#070d17"/></linearGradient><radialGradient id="glow"><stop stop-color="{accent}" stop-opacity=".55"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></radialGradient></defs>
<rect width="800" height="1000" fill="url(#bg)"/><circle cx="680" cy="285" r="290" fill="url(#glow)"/><path d="M0 820 800 470v530H0Z" fill="#0a1422" opacity=".7"/><path d="M520 100 745 225 620 445 395 320Z" fill="none" stroke="{accent}" stroke-opacity=".7" stroke-width="3"/><path d="M620 445 745 225v270L620 625Z" fill="{accent}" fill-opacity=".14" stroke="{accent}" stroke-opacity=".45" stroke-width="2"/><path d="M395 320v270l225 35V445Z" fill="{accent}" fill-opacity=".08" stroke="{accent}" stroke-opacity=".35" stroke-width="2"/>
<rect x="0" y="0" width="18" height="1000" fill="{accent}"/><text x="74" y="90" fill="#f5fbff" font-family="Arial,sans-serif" font-size="24" font-weight="700" letter-spacing="3">ZENOBEGLOBE</text><text x="74" y="132" fill="{accent}" font-family="Arial,sans-serif" font-size="14" font-weight="700" letter-spacing="5">GUIDES &amp; RESSOURCES</text>
<rect x="74" y="205" width="14" height="14" rx="7" fill="{accent}"/><text x="104" y="219" fill="#b9d3e8" font-family="Arial,sans-serif" font-size="15" font-weight="700" letter-spacing="2">{category}</text>
<text x="74" y="390" fill="#ffffff" font-family="Arial,sans-serif" font-size="55" font-weight="700">{tspans}</text><rect x="74" y="710" width="130" height="5" rx="2" fill="{accent}"/><text x="74" y="770" fill="#d9e9f6" font-family="Arial,sans-serif" font-size="20">Un guide pratique à lire et à utiliser.</text><text x="74" y="910" fill="{accent}" font-family="Arial,sans-serif" font-size="16" font-weight="700" letter-spacing="3">DOCUMENT PDF · ÉDITION GRATUITE</text></svg>'''


def _pdf_text(text, x, y, size=11, font="F1", color=(0.12, 0.19, 0.27)):
    encoded = text.encode("cp1252", errors="replace").hex().upper()
    return f"{color[0]} {color[1]} {color[2]} rg BT /{font} {size} Tf {x} {y} Td <{encoded}> Tj ET\n"


def build_pdf(resource):
    navy = (0.035, 0.075, 0.13)
    accent_hex = CATEGORY_ACCENTS[resource["category"]].lstrip("#")
    accent = tuple(int(accent_hex[i:i + 2], 16) / 255 for i in (0, 2, 4))
    category = CATEGORY_LABELS[resource["category"]]
    cover = ["0.035 0.075 0.13 rg 0 0 595 842 re f\n",
             f"{accent[0]} {accent[1]} {accent[2]} rg 0 0 16 842 re f\n",
             f"{accent[0]} {accent[1]} {accent[2]} rg 435 440 230 230 re f\n",
             "0.08 0.16 0.24 rg 435 440 230 230 re f\n"]
    cover.append(_pdf_text("ZENOBEGLOBE", 60, 770, 18, "F2", (0.96, 0.98, 1)))
    cover.append(_pdf_text("GUIDES & RESSOURCES", 60, 742, 9, "F2", accent))
    cover.append(_pdf_text(category, 60, 650, 9, "F2", accent))
    for i, line in enumerate(wrap(resource["title"], width=25, break_long_words=False)[:4]):
        cover.append(_pdf_text(line, 60, 580 - i * 39, 27, "F2", (0.98, 0.99, 1)))
    cover.append(_pdf_text("Un guide pratique à lire et à utiliser.", 60, 365, 12, "F1", (0.81, 0.88, 0.94)))
    cover.append(_pdf_text("DOCUMENT PDF · ÉDITION GRATUITE", 60, 78, 9, "F2", accent))
    pages = ["".join(cover)]

    body_pages = []
    current = []
    y = 745
    current.append(_pdf_text(resource["title"], 58, y, 19, "F2", navy))
    y -= 22
    current.append(_pdf_text(category, 58, y, 8, "F2", accent))
    y -= 33
    for raw_line in resource["content"].splitlines():
        line = raw_line.strip()
        if not line or line.startswith("# "):
            y -= 9
            continue
        heading = line.startswith("## ")
        if heading:
            line = line[3:].strip()
            lines = wrap(line, width=78, break_long_words=False)
            need = max(1, len(lines)) * 20 + 8
            if y - need < 65:
                body_pages.append("".join(current))
                current = []
                y = 745
            current.append(_pdf_text(lines[0], 58, y, 13, "F2", accent))
            y -= 20
            continue
        bullet = line.startswith("- ")
        if bullet:
            line = "• " + line[2:]
        lines = wrap(line, width=86 if not bullet else 82, break_long_words=False)
        needed = len(lines) * 14
        if y - needed < 60:
            body_pages.append("".join(current))
            current = []
            y = 745
        for paragraph_line in lines:
            current.append(_pdf_text(paragraph_line, 66 if bullet else 58, y, 10, "F1", navy))
            y -= 14
    if current:
        body_pages.append("".join(current))
    if not body_pages:
        body_pages = [""]

    for page_index, body in enumerate(body_pages, start=1):
        header = ["1 1 1 rg 0 0 595 842 re f\n", f"{accent[0]} {accent[1]} {accent[2]} rg 0 824 595 18 re f\n"]
        footer = [_pdf_text("ZENOBEGLOBE  ·  GUIDE GRATUIT", 58, 34, 8, "F2", (0.35, 0.43, 0.52)),
                  _pdf_text(str(page_index), 530, 34, 8, "F1", accent)]
        pages.append("".join(header) + body + "".join(footer))

    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    page_refs = []
    for index, content in enumerate(pages):
        page_obj = 5 + index * 2
        content_obj = page_obj + 1
        page_refs.append(f"{page_obj} 0 R")
        stream = content.encode("ascii")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_obj} 0 R >>".encode("ascii"))
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(page_refs)}] /Count {len(pages)} >>".encode("ascii")
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii"))
    return bytes(output)


class Command(BaseCommand):
    help = "Publie des ressources de lancement gratuites dans chaque domaine hors formation."

    def handle(self, *args, **options):
        for resource in RESOURCES:
            data = resource.copy()
            content = data.pop("content")
            product, created = DigitalProduct.objects.update_or_create(
                slug=data["slug"],
                defaults={
                    **data,
                    "price_fcfa": 0,
                    "is_featured": True,
                    "is_new": True,
                    "is_published": True,
                    "review_status": DigitalProduct.ReviewStatus.PUBLISHED,
                    "is_external": False,
                    "external_url": "",
                },
            )
            if product.file:
                product.file.delete(save=False)
            product.file.save(f"{product.slug}.pdf", ContentFile(build_pdf(resource)), save=False)
            if product.cover_image:
                product.cover_image.delete(save=False)
            product.cover_image.save(f"{product.slug}-cover.svg", ContentFile(build_cover_svg(resource).encode("utf-8")), save=False)
            product.save()
            action = "publiée" if created else "mise à jour"
            self.stdout.write(f"{action} : {product.title}")
        DigitalProduct.objects.update_or_create(
            slug="pere-riche-pere-pauvre-edition-20e-anniversaire",
            defaults={
                "title": "Père riche, père pauvre — édition 20e anniversaire",
                "product_type": DigitalProduct.ProductType.BOOK,
                "category": "professional",
                "short_description": "Le livre de Robert T. Kiyosaki sur l’éducation financière, avec un extrait consultable chez le libraire partenaire.",
                "description": "Livre protégé par le droit d’auteur. Zenobeglobe ne distribue pas de copie. Consultez l’extrait et les options de lecture ou d’achat autorisées sur Numilog.",
                "price_fcfa": 0,
                "image_url": "https://couverture.numilog.com/9782892259551_w300.jpg",
                "external_url": "https://www.numilog.com/1437182/pere-riche-pere-pauvre--edition-20e-anniversaire.ebook",
                "is_external": True,
                "is_featured": True,
                "is_new": False,
                "is_published": True,
                "review_status": DigitalProduct.ReviewStatus.PUBLISHED,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"{len(RESOURCES)} guides PDF et le livre partenaire sont publiés."))
