from datetime import UTC, date, datetime, time
from unittest.mock import Mock

import pytest

from nextgisweb.lib.geometry import Geometry

from nextgisweb.feature_layer import FIELD_TYPE, Feature
from nextgisweb.raster_layer import RasterLayer
from nextgisweb.spatial_ref_sys import SRS
from nextgisweb.spatial_ref_sys.model import WKT_EPSG_3857
from nextgisweb.vector_layer import VectorLayer

from qgis_headless import Style

from .. import model
from ..model import QgisRasterStyle, QgisStyleFormat, QgisVectorStyle


@pytest.mark.parametrize(
    "datatype, value, expected",
    [
        (FIELD_TYPE.DATE, date(2026, 1, 2), date(2026, 1, 2)),
        (FIELD_TYPE.TIME, time(12, 34), time(12, 34)),
        (FIELD_TYPE.TIME, time(12, 34, 56, 123000), (12, 34, 56)),
        (FIELD_TYPE.DATETIME, datetime(2026, 1, 2), datetime(2026, 1, 2)),
        (FIELD_TYPE.DATETIME, datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), (2026, 1, 2, 3, 4, 5)),
        (FIELD_TYPE.JSON, {"value": [True, None, 3]}, {"value": [True, None, 3]}),
        (FIELD_TYPE.JSON, {"value": 2**63}, '{"value":9223372036854775808}'),
        (FIELD_TYPE.JSON, [1, 2], "[1,2]"),
        (FIELD_TYPE.JSON, None, None),
    ],
)
def test_render_field_value(datatype, value, expected):
    assert model._render_field_value(datatype, value) == expected


def test_style_cache_key_includes_layer_schema():
    srs = SRS(id=3857, wkt=WKT_EPSG_3857)
    vector = VectorLayer(geometry_type="POINT", srs=srs)
    vector.setup_from_fields([{"keyname": "value", "datatype": FIELD_TYPE.INTEGER}])
    vector_style = QgisVectorStyle(
        parent=vector, qgis_format=QgisStyleFormat.QML_FILE, qgis_fileobj_id=1
    )
    key = model._cache_key(vector_style)
    vector.fields[0].keyname = "renamed"
    assert model._cache_key(vector_style) != key

    raster = RasterLayer(srs=srs, dtype="Byte", band_count=3, xsize=64, ysize=64)
    raster_style = QgisRasterStyle(
        parent=raster, qgis_format=QgisStyleFormat.QML_FILE, qgis_fileobj_id=1
    )
    key = model._cache_key(raster_style)
    raster.dtype = "UInt16"
    assert model._cache_key(raster_style) != key


@pytest.mark.parametrize(
    "values, visible",
    [
        pytest.param((), False, id="empty"),
        pytest.param((5,), False, id="filtered"),
        pytest.param((10,), True, id="first"),
        pytest.param((5, 10), True, id="second"),
    ],
)
def test_render_vector_schema(values, visible, test_data, ngw_env, monkeypatch):
    ngw_env.qgis.qgis_init()
    srs = SRS(id=3857, wkt=WKT_EPSG_3857)
    vector = VectorLayer(geometry_type="POINT", srs=srs)
    vector.setup_from_fields(
        [
            {"keyname": "value", "datatype": FIELD_TYPE.INTEGER},
            {"keyname": "unused", "datatype": FIELD_TYPE.INTEGER},
        ]
    )
    qml = (test_data / "zero" / "placeholder.qml").read_text()
    qml = qml.replace("/* {{{ */ FALSE /* }}} */", "&quot;value&quot; = 10")
    resource = QgisVectorStyle(parent=vector, qgis_format=QgisStyleFormat.QML_FILE)
    params = resource._headless_kwargs()
    assert params["layer_schema"] is not None
    style = Style.from_string(qml, **params)
    assert style.used_attributes() == {"value"}

    query = Mock()
    rows = (
        Feature(id=fid, fields={"value": value}, geom=Geometry.from_wkt("POINT (0 0)"))
        for fid, value in enumerate(values, 1)
    )
    query.return_value = rows
    monkeypatch.setattr(VectorLayer, "feature_query", lambda self: query)
    monkeypatch.setattr(model, "read_style", lambda resource: style)

    image = resource.render_request(srs).render_extent((-1, -1, 1, 1), (64, 64))
    query.fields.assert_called_once_with("value")
    if values:
        assert image is not None
        assert (image.getchannel("A").getbbox() is not None) == visible
    else:
        assert image is None


def test_raster_schema_uses_persisted_metadata(test_data, ngw_env, monkeypatch):
    ngw_env.qgis.qgis_init()
    srs = SRS(id=3857, wkt=WKT_EPSG_3857)
    raster = RasterLayer(srs=srs, dtype="Byte", band_count=4, xsize=64, ysize=64)
    open_dataset = Mock(side_effect=AssertionError("schema preparation must not open GDAL"))
    monkeypatch.setattr(RasterLayer, "gdal_dataset", open_dataset)
    resource = QgisRasterStyle(parent=raster, qgis_format=QgisStyleFormat.QML_FILE)
    params = resource._headless_kwargs()
    assert params["layer_schema"] is not None
    style = Style.from_file(test_data / "raster" / "rounds_334.qml", **params)
    assert "rasterrenderer" in style.to_string()
    open_dataset.assert_not_called()
