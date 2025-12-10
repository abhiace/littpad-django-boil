import os
import json
import requests
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.contrib.auth import get_user_model
from simple_history.models import HistoricalRecords

from .storage import resolve_download_url
from django.contrib.postgres.fields import ArrayField

User = get_user_model()