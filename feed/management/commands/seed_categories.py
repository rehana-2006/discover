from django.core.management.base import BaseCommand

from feed.models import Category

DEFAULT_CATEGORIES = [
    ('Programming', 'Software development, tutorials, and computer science.'),
    ('Gaming', 'Gameplay, reviews, and esports.'),
    ('Science', 'Physics, biology, space, and experiments.'),
    ('Music', 'Original tracks, covers, and music production.'),
    ('Design', 'UI/UX, illustration, and motion graphics.'),
    ('Education', 'Courses, lectures, and explainers.'),
    ('Technology', 'Hardware, gadgets, and tech news.'),
    ('Cooking', 'Recipes, techniques, and food culture.'),
]


class Command(BaseCommand):
    help = 'Seed default DiscoverPlatform categories.'

    def handle(self, *args, **options):
        created_count = 0
        for name, description in DEFAULT_CATEGORIES:
            _, created = Category.objects.get_or_create(
                name=name,
                defaults={'description': description},
            )
            if created:
                created_count += 1
        self.stdout.write(self.style.SUCCESS(f'Seeded {created_count} categories.'))
