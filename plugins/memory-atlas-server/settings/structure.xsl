<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="text" encoding="utf-8" omit-xml-declaration="yes"/>
  <xsl:variable name="digits" select="'0123456789'"/>
  <xsl:variable name="address" select="'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:$'"/>
  <xsl:template match="/">
    <xsl:text>### Объекты и контрольные точки&#10;&#10;</xsl:text>
    <xsl:text>Разобрано частей </xsl:text><xsl:value-of select="count(inventory/part)"/>
    <xsl:text> из </xsl:text><xsl:value-of select="number(inventory/@total)"/>
    <xsl:text>. Показаны первые адреса. Содержимое полей и скрытых частей не приводится.&#10;</xsl:text>
    <xsl:for-each select="inventory/part">
      <xsl:text>&#10;#### </xsl:text><xsl:value-of select="@name"/><xsl:text>&#10;&#10;</xsl:text>
      <xsl:apply-templates select="*" mode="map"/>
    </xsl:for-each>
  </xsl:template>
  <xsl:template match="*[local-name()='workbook']" mode="map">
    <xsl:variable name="sheets" select=".//*[local-name()='sheet']"/>
    <xsl:text>Листов </xsl:text><xsl:value-of select="count($sheets)"/>
    <xsl:text>, скрытых </xsl:text><xsl:value-of select="count($sheets[@state='hidden' or @state='veryHidden'])"/>
    <xsl:text>, определённых имён </xsl:text><xsl:value-of select="count(.//*[local-name()='definedName'])"/>
    <xsl:text>. Сверьте порядок листов и идентификаторы связей через xl/_rels/workbook.xml.rels. Номер файла листа может отличаться от позиции вкладки.&#10;</xsl:text>
  </xsl:template>
  <xsl:template match="*[local-name()='worksheet']" mode="map">
    <xsl:variable name="cells" select=".//*[local-name()='sheetData']/*[local-name()='row']/*[local-name()='c']"/>
    <xsl:variable name="rows" select=".//*[local-name()='row']"/>
    <xsl:text>Строк </xsl:text><xsl:value-of select="count($rows)"/>
    <xsl:text>, ячеек </xsl:text><xsl:value-of select="count($cells)"/>
    <xsl:text>, формул </xsl:text><xsl:value-of select="count($cells/*[local-name()='f'])"/>
    <xsl:text>, объединений </xsl:text><xsl:value-of select="count(.//*[local-name()='mergeCell'])"/>
    <xsl:text>, скрытых строк </xsl:text><xsl:value-of select="count($rows[@hidden='1' or @hidden='true'])"/>
    <xsl:text>, проверок данных </xsl:text><xsl:value-of select="count(.//*[local-name()='dataValidation'])"/>
    <xsl:text>.&#10;&#10;Первые 96 ячеек в порядке листа&#10;&#10;</xsl:text>
    <xsl:for-each select="$cells[position() &lt;= 96]">
      <xsl:if test="@r and string-length(@r)&lt;20 and translate(@r,$address,'')=''">
        <xsl:text>- </xsl:text><xsl:value-of select="@r"/><xsl:text> · </xsl:text>
        <xsl:choose>
          <xsl:when test="*[local-name()='f']">формула, сверить зависимости и пересчёт</xsl:when>
          <xsl:when test="@t='s'">ссылка на общую строку, сверить sharedStrings.xml</xsl:when>
          <xsl:when test="@t='inlineStr' or @t='str'">текст, сохранить формат и ведущие нули</xsl:when>
          <xsl:when test="@t='b'">логическое значение</xsl:when>
          <xsl:when test="@t='e'">ошибка расчёта</xsl:when>
          <xsl:when test="@t='d'">дата, сверить систему дат</xsl:when>
          <xsl:when test="not(*[local-name()='v'])">нет значения, проверить пропуск</xsl:when>
          <xsl:otherwise>числовое поле, проверить единицы и маску отображения</xsl:otherwise>
        </xsl:choose>
        <xsl:if test="@s and translate(@s,$digits,'')=''"><xsl:text> · стиль </xsl:text><xsl:value-of select="number(@s)"/></xsl:if>
        <xsl:text>&#10;</xsl:text>
      </xsl:if>
    </xsl:for-each>
  </xsl:template>
  <xsl:template match="*[local-name()='document' or local-name()='hdr' or local-name()='ftr']" mode="map">
    <xsl:text>Абзацев </xsl:text><xsl:value-of select="count(.//*[local-name()='p'])"/>
    <xsl:text>, таблиц </xsl:text><xsl:value-of select="count(.//*[local-name()='tbl'])"/>
    <xsl:text>, секций </xsl:text><xsl:value-of select="count(.//*[local-name()='sectPr'])"/>
    <xsl:text>, полей </xsl:text><xsl:value-of select="count(.//*[local-name()='instrText' or local-name()='fldSimple'])"/>
    <xsl:text>, элементов управления </xsl:text><xsl:value-of select="count(.//*[local-name()='sdt'])"/>
    <xsl:text>, закладок </xsl:text><xsl:value-of select="count(.//*[local-name()='bookmarkStart'])"/>
    <xsl:text>, рисунков </xsl:text><xsl:value-of select="count(.//*[local-name()='drawing'])"/>
    <xsl:text>.&#10;&#10;</xsl:text>
    <xsl:for-each select="(.//*[local-name()='tbl'])[position() &lt;= 48]">
      <xsl:text>- Таблица </xsl:text><xsl:value-of select="position()"/>
      <xsl:text> · строк </xsl:text><xsl:value-of select="count(*[local-name()='tr'])"/>
      <xsl:text> · ячеек первой строки </xsl:text><xsl:value-of select="count(*[local-name()='tr'][1]/*[local-name()='tc'])"/>
      <xsl:text> · признаков объединения </xsl:text><xsl:value-of select="count(.//*[local-name()='gridSpan' or local-name()='vMerge'])"/>
      <xsl:text>. Сверьте сетку, повторы заголовков и переносы на следующую страницу.&#10;</xsl:text>
    </xsl:for-each>
    <xsl:for-each select="(.//*[local-name()='sdt' or local-name()='fldSimple' or local-name()='instrText'])[position() &lt;= 48]">
      <xsl:text>- Поле </xsl:text><xsl:value-of select="position()"/><xsl:text> · </xsl:text>
      <xsl:value-of select="local-name()"/><xsl:text> · предшествующих абзацев </xsl:text>
      <xsl:value-of select="count(preceding::*[local-name()='p'])"/><xsl:text>. Сверьте источник данных перед обновлением.&#10;</xsl:text>
    </xsl:for-each>
  </xsl:template>
  <xsl:template match="*[local-name()='sld']" mode="map">
    <xsl:variable name="shapes" select=".//*[local-name()='sp' or local-name()='pic' or local-name()='grpSp' or local-name()='graphicFrame' or local-name()='cxnSp']"/>
    <xsl:text>Объектов, включая группы и их содержимое, </xsl:text><xsl:value-of select="count($shapes)"/>
    <xsl:text>. Положение в EMU указано в системе координат родителя. Сверьте преобразование группы и макет слайда.&#10;&#10;</xsl:text>
    <xsl:for-each select="$shapes[position() &lt;= 64]">
      <xsl:variable name="id" select="(.//*[local-name()='cNvPr'])[1]/@id"/>
      <xsl:variable name="offset" select="(.//*[local-name()='xfrm']/*[local-name()='off'])[1]"/>
      <xsl:variable name="placeholder" select="(.//*[local-name()='ph'])[1]"/>
      <xsl:text>- </xsl:text><xsl:value-of select="position()"/><xsl:text>. </xsl:text><xsl:value-of select="local-name()"/>
      <xsl:if test="$id"><xsl:text> · ID </xsl:text><xsl:value-of select="number($id)"/></xsl:if>
      <xsl:if test="$offset"><xsl:text> · X </xsl:text><xsl:value-of select="number($offset/@x)"/><xsl:text>, Y </xsl:text><xsl:value-of select="number($offset/@y)"/></xsl:if>
      <xsl:if test="not($offset)"><xsl:text> · координаты в объекте не заданы, проверить макет и образец</xsl:text></xsl:if>
      <xsl:if test="$placeholder"><xsl:text> · заполнитель</xsl:text>
        <xsl:if test="$placeholder/@idx"><xsl:text> № </xsl:text><xsl:value-of select="number($placeholder/@idx)"/></xsl:if>
        <xsl:if test="$placeholder/@type='title' or $placeholder/@type='ctrTitle'"><xsl:text> заголовка</xsl:text></xsl:if>
      </xsl:if>
      <xsl:text> · текстовых фрагментов </xsl:text><xsl:value-of select="count(.//*[local-name()='t'])"/>
      <xsl:text> · вложенность </xsl:text><xsl:value-of select="count(ancestor::*[local-name()='grpSp'])"/><xsl:text>&#10;</xsl:text>
    </xsl:for-each>
  </xsl:template>
  <xsl:template match="*" mode="map" priority="-1">
    <xsl:text>Структура требует сверки в исходном редакторе.&#10;</xsl:text>
  </xsl:template>
</xsl:stylesheet>
