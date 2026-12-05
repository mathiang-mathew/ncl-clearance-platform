"""
Plain titles for the admin list pages: "Companies" rather than Django's
"Select company to change". Every ModelAdmin of the platform uses this.
"""


class PlainListTitle:
    def changelist_view(self, request, extra_context=None):
        title = self.model._meta.verbose_name_plural.capitalize()
        extra_context = {"title": title, **(extra_context or {})}
        return super().changelist_view(request, extra_context)
