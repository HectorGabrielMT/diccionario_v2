from django.db import models
import os


class Diccionario(models.Model):
    nombre = models.CharField(max_length=255, unique=True)
    autor = models.CharField(max_length=255)
    descripcion = models.TextField(blank=True)
    fecha_creacion = models.DateTimeField()
    fecha_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'diccionario'
        verbose_name = "Diccionario"
        verbose_name_plural = "Diccionarios"

    def __str__(self):
        return self.nombre
    



def path_documentos(instance, filename):
    # Organiza por ID de diccionario: documentos/1/archivo.pdf
    return f'documentos/{instance.diccionario.id}/{filename}'

class Documento(models.Model):
    diccionario = models.ForeignKey(Diccionario, on_delete=models.CASCADE, related_name='documentos')
    archivo = models.FileField(upload_to=path_documentos)
    nombre = models.CharField(max_length=255, db_index=True)
    termino = models.CharField(max_length=255, null=True, blank=True, db_index=True)
    fecha_subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'documento'
        ordering = ['-fecha_subida']

    @property
    def is_image(self):
        extensions = ('.png', '.jpg', '.jpeg', '.gif', '.webp')
        return self.archivo.name.lower().endswith(extensions) if self.archivo else False

    @property
    def is_pdf(self):
        return self.archivo.name.lower().endswith('.pdf') if self.archivo else False

    def __str__(self):
        return f"{self.nombre} ({self.diccionario.nombre})"