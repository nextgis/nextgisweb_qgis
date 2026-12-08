# // crater >= 2.4.0.dev0

from ngwdocker import PackageBase
from ngwdocker.base import AppImage
from ngwdocker.util import git_ls_files


class Package(PackageBase):
    pass


@AppImage.on_apt.handler
def on_apt(event: AppImage.on_apt) -> None:
    this_package = event.context.packages.get("nextgisweb_qgis")
    qgis_version = this_package.settings.get("qgis_version")

    def _with_qgis_version(pkg):
        return f'"{pkg}={qgis_version}"' if qgis_version else pkg

    event.add_repository(
        name="qgis",
        url="https://qgis.org/ubuntu-ltr",
        suite="$(lsb_release -sc)",
        component="main",
        # Alt URL: https://qgis.org/downloads/qgis-archive-keyring.gpg
        key="https://download.qgis.org/downloads/qgis-archive-keyring.gpg",
    )

    # Package qgis-providers-common is required to get standard icons working.
    # TODO: Don't install package with its dependecies, just download it and
    # extract files to /usr/share/qgis/svg
    event.package(
        _with_qgis_version("libqgis-dev"),
        _with_qgis_version("qgis-providers-common"),
        "build-essential",
        "cmake",
        "qt5-image-formats-plugins",
    )


@AppImage.on_package_files.handler
def on_package_files(event):
    if event.package.name == "nextgisweb_qgis":
        event.files.extend(git_ls_files(event.package.path / "qgis_headless"))


@AppImage.on_virtualenv.handler
def on_virtualenv(event):
    event.prologue(
        "qgis_headless_src=${CRATER_ROOT}/package/nextgisweb_qgis/qgis_headless",
    )
    event.requirement("$qgis_headless_src")


@AppImage.on_config.handler
def on_config(event):
    event.image.config_set("qgis", "svg_path", "/usr/share/qgis/svg")
    qgis_headless_path = "${CRATER_ROOT}/package/nextgisweb_qgis"
    event.image.config_set("qgis", "test.qgis_headless_path", qgis_headless_path)
