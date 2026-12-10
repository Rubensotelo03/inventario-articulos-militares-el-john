# Manual de usuario

## 1. Iniciar y cerrar el sistema

1. Abre **Artículos Militares El John** desde el acceso directo o ejecuta la aplicación instalada.
2. El sistema abre el navegador con la dirección `http://127.0.0.1:8080`.
3. Para cerrar, usa **Cerrar Sistema** en la aplicación y espera a que se detenga el servidor antes de cerrar la ventana.

La aplicación puede abrirse en un teléfono conectado a la misma red mediante la dirección IP local del equipo que la ejecuta, si el Firewall lo permite. No lo hagas en redes públicas: el sistema no tiene usuarios ni contraseña.

## 2. Inventario

En **Inventario** puedes registrar y consultar artículos:

1. En **Registrar Artículo Nuevo**, escribe el código de barras, nombre, cantidad y precio.
2. Guarda el registro. Si el código ya existe, revisa el aviso: el sistema puede sumar la cantidad al artículo existente.
3. Busca productos en el catálogo por nombre o talla.
4. Usa **+** y **−** para ajustar existencias. Los campos de código, nombre, precio y cantidad también permiten edición directa al hacer doble clic.
5. Usa el botón del carrito para agregar el producto directamente a una venta, o el botón de eliminar para quitarlo del catálogo.

El catálogo también permite cambios masivos de precio y edición masiva de nombres. **Alta Rápida de Variantes** crea artículos para varias tallas a partir de un nombre base, precio y cantidad inicial. Revisa los artículos seleccionados y el precio antes de confirmar una acción masiva.

## 3. Registrar una venta

1. Abre **Caja / Ventas**.
2. Escanea el código de barras o escribe el código en **Lector de Ventas**. También puedes agregar artículos desde el catálogo.
3. Comprueba los artículos, cantidades y total. Ajusta o vacía el carrito si es necesario.
4. Pulsa **Confirmar Compra** y selecciona si la venta requiere factura.
5. Elige el método de pago y confirma. Para ventas marcadas para factura, la aplicación calcula IVA del 16 %.
6. Entrega el ticket impreso. Si necesitas otra copia, usa **Reimprimir Último Ticket**.

La venta se guarda con un folio y descuenta las unidades vendidas del inventario. Si la impresora no está disponible, revisa el archivo de simulación de tickets en la carpeta de datos indicada en el [manual de mantenimiento](manual-mantenimiento.md).

## 4. Cancelar una venta reciente

La opción **Cancelar venta** está disponible durante los 15 minutos posteriores a la venta. Al cancelarla, el sistema marca la venta como cancelada y devuelve las unidades al inventario. No se puede cancelar de esta forma una venta que ya tenga un cambio o devolución registrado.

Para corregir una venta más antigua, usa **Cambios y Devoluciones** en lugar de cancelar.

## 5. Cambios y devoluciones

1. Abre **Cambios y Devoluciones**.
2. Busca la venta por folio y, si hace falta, ajusta el periodo de búsqueda.
3. Selecciona la venta y especifica los artículos y cantidades que se devuelven.
4. Si hay artículos nuevos, escanea o escribe su código y agrégalos.
5. Revisa los totales devuelto/nuevo y la diferencia. Si existe una diferencia, selecciona el método de pago solicitado por la aplicación.
6. Pulsa **Procesar** y verifica el comprobante.

No es posible devolver más unidades de las vendidas menos las devoluciones ya registradas. El sistema actualiza el stock y conserva el movimiento en el historial.

## 6. Historial semanal

En **Historial Semanal** puedes consultar el total recaudado, el total facturado, las ventas normales, los métodos de pago y los cambios/devoluciones del periodo. Usa los controles de navegación para consultar otras semanas. **Imprimir Semana** genera un resumen en la impresora de tickets.

## 7. Uso en pantalla pequeña

La vista móvil está pensada principalmente para consultar inventario y resúmenes. Algunas funciones de caja, cambios, impresión y edición no están disponibles en pantallas pequeñas.

## 8. Problemas frecuentes

| Problema | Qué revisar |
| --- | --- |
| No abre la página | Confirma que el programa siga ejecutándose. Abre `http://127.0.0.1:8080` en el mismo equipo y revisa que el puerto 8080 no esté ocupado. |
| No imprime el ticket | Comprueba que Windows detecte la impresora configurada como `GTP582 Printer(2)`, que esté encendida y con papel. |
| No aparece un producto | Comprueba el código escaneado, busca por nombre y revisa que el artículo no se haya eliminado. |
| No se puede completar la venta | Revisa que el carrito tenga artículos y que exista stock suficiente. |
| No se encuentra una venta para devolución | Verifica el folio y el periodo de búsqueda; las ventas canceladas no están disponibles para cambios. |
| Se cambió de computadora | Copia la base de datos y los respaldos siguiendo el [manual de mantenimiento](manual-mantenimiento.md). |
