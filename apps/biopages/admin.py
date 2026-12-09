from django.contrib import admin

from .models import BioLink, BioPage


class BioLinkInline(admin.TabularInline):
    model = BioLink
    extra = 0
    fields = ("label", "url", "position", "is_active", "clicks")


@admin.register(BioPage)
class BioPageAdmin(admin.ModelAdmin):
    list_display = ("owner", "title", "theme", "is_published", "updated_at")
    list_filter = ("is_published", "theme")
    search_fields = ("owner__username", "title", "bio")
    inlines = [BioLinkInline]
