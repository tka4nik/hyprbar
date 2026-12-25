import fabric
from fabric.utils import FormattedString, bulk_replace
from fabric.widgets.box import Box
from fabric.hyprland.widgets import HyprlandLanguage


class Language(Box):
    def __init__(self, **kwargs):
        super().__init__(name="language_box", **kwargs)
        self.language = HyprlandLanguage(
            name="language",
            formatter=FormattedString(
                            "{replace_lang(language)}",
                            replace_lang=lambda lang: bulk_replace(
                                lang,
                                (r".*Eng.*", r".*Ru.*"),
                                ("en", "ru"),
                                regex=True,
                            ),
                        ),
        )
        self.children = [self.language]