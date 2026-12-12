from django.db import models


class FuelStation(models.Model):
    opis_id = models.IntegerField(unique=True, db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=120, db_index=True)
    state = models.CharField(max_length=4, db_index=True)
    rack_id = models.IntegerField(null=True, blank=True)
    retail_price = models.FloatField(db_index=True)
    latitude = models.FloatField(db_index=True)
    longitude = models.FloatField(db_index=True)
    raw_rows_count = models.IntegerField(default=1)

    class Meta:
        ordering = ["retail_price", "opis_id"]

    def __str__(self) -> str:
        return f"{self.name} ({self.city}, {self.state}) - ${self.retail_price:.3f}"


class USCity(models.Model):
    norm_name = models.CharField(max_length=160, db_index=True)
    state = models.CharField(max_length=4, db_index=True)
    display_name = models.CharField(max_length=200)
    latitude = models.FloatField()
    longitude = models.FloatField()

    class Meta:
        indexes = [
            models.Index(fields=["norm_name", "state"]),
        ]

    def __str__(self) -> str:
        return self.display_name


class GeocodeCache(models.Model):
    query_key = models.CharField(max_length=255, unique=True, db_index=True)
    display_name = models.CharField(max_length=255)
    latitude = models.FloatField()
    longitude = models.FloatField()
    state = models.CharField(max_length=16, blank=True, default="")
    source = models.CharField(max_length=40, default="photon")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.query_key} -> {self.display_name}"
