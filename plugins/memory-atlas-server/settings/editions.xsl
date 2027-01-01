<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="text" encoding="utf-8" omit-xml-declaration="yes"/>
  <xsl:key name="shared" match="*[local-name()='sst']/*[local-name()='si']" use="count(preceding-sibling::*)"/>
  <xsl:template match="/">
    <xsl:if test="count(inventory/part) &lt; number(inventory/@total)">
      <xsl:text>Частичная структура · </xsl:text><xsl:value-of select="count(inventory/part)"/>
      <xsl:text> из </xsl:text><xsl:value-of select="inventory/@total"/><xsl:text> частей&#10;</xsl:text>
    </xsl:if>
    <xsl:for-each select="inventory/part">
      <xsl:sort select="number(substring-before(substring-after(@name,'slides/slide'),'.xml'))" data-type="number"/>
      <xsl:sort select="number(substring-before(substring-after(@name,'sheets/sheet'),'.xml'))" data-type="number"/>
      <xsl:apply-templates select="*"/>
    </xsl:for-each>
  </xsl:template>
  <xsl:template match="*[local-name()='worksheet']">
    <xsl:variable name="file" select="../@name"/>
    <xsl:variable name="rel" select="/inventory/part[@name='xl/_rels/workbook.xml.rels']//*[local-name()='Relationship'][@Target=substring-after($file,'xl/') or @Target=concat('/',$file) or @Target=$file]/@Id"/>
    <xsl:variable name="name" select="/inventory/part[@name='xl/workbook.xml']//*[local-name()='sheet'][@*[local-name()='id']=$rel]/@name"/>
    <xsl:variable name="sheet"><xsl:choose><xsl:when test="$name"><xsl:value-of select="$name"/></xsl:when><xsl:otherwise><xsl:value-of select="$file"/></xsl:otherwise></xsl:choose></xsl:variable>
    <xsl:text># Лист · </xsl:text><xsl:value-of select="$sheet"/><xsl:text> · </xsl:text><xsl:value-of select="$file"/><xsl:text>&#10;</xsl:text>
    <xsl:for-each select=".//*[local-name()='sheetData']/*[local-name()='row']/*[local-name()='c']">
      <xsl:value-of select="$sheet"/><xsl:text>!</xsl:text><xsl:value-of select="@r"/><xsl:text>&#9;</xsl:text>
      <xsl:variable name="v" select="*[local-name()='v']"/>
      <xsl:choose>
        <xsl:when test="@t='s'"><xsl:choose>
          <xsl:when test="key('shared',number($v))"><xsl:for-each select="key('shared',number($v))//*[local-name()='t']"><xsl:value-of select="translate(.,'&#9;&#10;&#13;','   ')"/></xsl:for-each></xsl:when>
          <xsl:otherwise><xsl:text>[общая строка </xsl:text><xsl:value-of select="$v"/><xsl:text>]</xsl:text></xsl:otherwise>
        </xsl:choose></xsl:when>
        <xsl:when test="@t='inlineStr'"><xsl:for-each select=".//*[local-name()='t']"><xsl:value-of select="translate(.,'&#9;&#10;&#13;','   ')"/></xsl:for-each></xsl:when>
        <xsl:when test="@t='b'"><xsl:choose><xsl:when test="$v=1">ИСТИНА</xsl:when><xsl:otherwise>ЛОЖЬ</xsl:otherwise></xsl:choose></xsl:when>
        <xsl:otherwise><xsl:value-of select="$v"/></xsl:otherwise>
      </xsl:choose>
      <xsl:if test="*[local-name()='f']"><xsl:text>&#9;=</xsl:text><xsl:value-of select="translate(*[local-name()='f'],'&#9;&#10;&#13;','   ')"/></xsl:if>
      <xsl:if test="@s"><xsl:text>&#9;стиль </xsl:text><xsl:value-of select="@s"/></xsl:if>
      <xsl:text>&#10;</xsl:text>
    </xsl:for-each>
    <xsl:for-each select=".//*[local-name()='mergeCell']"><xsl:text>Объединение · </xsl:text><xsl:value-of select="@ref"/><xsl:text>&#10;</xsl:text></xsl:for-each>
  </xsl:template>
  <xsl:template match="*[local-name()='document' or local-name()='hdr' or local-name()='ftr']">
    <xsl:text># </xsl:text><xsl:value-of select="../@name"/><xsl:text>&#10;</xsl:text>
    <xsl:for-each select=".//*[local-name()='p']">
      <xsl:choose>
        <xsl:when test="ancestor::*[local-name()='tc']">
          <xsl:text>Таблица </xsl:text><xsl:value-of select="count(ancestor::*[local-name()='tbl'][1]/preceding::*[local-name()='tbl'])+1"/>
          <xsl:text> · строка </xsl:text><xsl:value-of select="count(ancestor::*[local-name()='tr'][1]/preceding-sibling::*[local-name()='tr'])+1"/>
          <xsl:text> · ячейка </xsl:text><xsl:value-of select="count(ancestor::*[local-name()='tc'][1]/preceding-sibling::*[local-name()='tc'])+1"/>
        </xsl:when>
        <xsl:otherwise><xsl:text>Абзац </xsl:text><xsl:value-of select="position()"/></xsl:otherwise>
      </xsl:choose>
      <xsl:variable name="style" select="*[local-name()='pPr']/*[local-name()='pStyle']/@*[local-name()='val']"/>
      <xsl:if test="$style"><xsl:text> · </xsl:text><xsl:value-of select="$style"/></xsl:if>
      <xsl:text>&#9;</xsl:text><xsl:for-each select=".//*[local-name()='t' or local-name()='tab' or local-name()='br']">
        <xsl:choose><xsl:when test="local-name()='t'"><xsl:value-of select="translate(.,'&#9;&#10;&#13;','   ')"/></xsl:when><xsl:otherwise><xsl:text> </xsl:text></xsl:otherwise></xsl:choose>
      </xsl:for-each><xsl:text>&#10;</xsl:text>
    </xsl:for-each>
  </xsl:template>
  <xsl:template match="*[local-name()='sld']">
    <xsl:variable name="file" select="../@name"/>
    <xsl:variable name="rel" select="/inventory/part[@name='ppt/_rels/presentation.xml.rels']//*[local-name()='Relationship'][@Target=substring-after($file,'ppt/') or @Target=concat('/',$file)]/@Id"/>
    <xsl:variable name="slide" select="/inventory/part[@name='ppt/presentation.xml']//*[local-name()='sldId'][@*[local-name()='id']=$rel]"/>
    <xsl:text># </xsl:text>
    <xsl:if test="$slide"><xsl:text>Слайд </xsl:text><xsl:value-of select="count($slide/preceding-sibling::*)+1"/><xsl:text> · </xsl:text></xsl:if>
    <xsl:variable name="size" select="/inventory/part[@name='ppt/presentation.xml']//*[local-name()='sldSz'][1]"/>
    <xsl:value-of select="$file"/>
    <xsl:if test="$size/@cx and $size/@cy">
      <xsl:text> · размер </xsl:text><xsl:value-of select="$size/@cx"/><xsl:text>×</xsl:text><xsl:value-of select="$size/@cy"/>
    </xsl:if>
    <xsl:text>&#10;</xsl:text>
    <xsl:for-each select=".//*[local-name()='sp' or local-name()='pic' or local-name()='graphicFrame' or local-name()='cxnSp' or local-name()='grpSp']">
      <xsl:variable name="id" select="*/*[local-name()='cNvPr'][1]"/>
      <xsl:variable name="pt" select="(*/*[local-name()='xfrm']|*[local-name()='xfrm'])[1]"/>
      <xsl:text>Объект </xsl:text><xsl:value-of select="$id/@id"/><xsl:text>&#9;</xsl:text><xsl:value-of select="translate($id/@name,'&#9;&#10;&#13;','   ')"/>
      <xsl:text>&#9;</xsl:text><xsl:value-of select="local-name()"/>
      <xsl:if test="$pt"><xsl:text>&#9;EMU </xsl:text><xsl:value-of select="$pt/*[local-name()='off']/@x"/><xsl:text>,</xsl:text><xsl:value-of select="$pt/*[local-name()='off']/@y"/><xsl:text> + </xsl:text><xsl:value-of select="$pt/*[local-name()='ext']/@cx"/><xsl:text>×</xsl:text><xsl:value-of select="$pt/*[local-name()='ext']/@cy"/></xsl:if>
      <xsl:if test="local-name()!='grpSp'">
        <xsl:text>&#9;</xsl:text>
        <xsl:for-each select=".//*[local-name()='p']"><xsl:if test="position() &gt; 1"><xsl:text> / </xsl:text></xsl:if>
          <xsl:for-each select=".//*[local-name()='t']"><xsl:value-of select="translate(.,'&#9;&#10;&#13;','   ')"/></xsl:for-each>
        </xsl:for-each>
      </xsl:if>
      <xsl:variable name="sp" select="*[local-name()='spPr' or local-name()='grpSpPr']"/>
      <xsl:variable name="run" select="(.//*[local-name()='rPr' or local-name()='defRPr'])[1]"/>
      <xsl:text>&#9;Форма=</xsl:text><xsl:value-of select="$sp/*[local-name()='prstGeom']/@prst"/>
      <xsl:text>&#9;Фон=</xsl:text><xsl:value-of select="$sp/*[local-name()='solidFill']/*[local-name()='srgbClr']/@val"/>
      <xsl:text>&#9;Цвет=</xsl:text><xsl:value-of select="$run/*[local-name()='solidFill']/*[local-name()='srgbClr']/@val"/>
      <xsl:text>&#9;Размер=</xsl:text><xsl:value-of select="$run/@sz"/>
      <xsl:text>&#9;Жирность=</xsl:text><xsl:value-of select="$run/@b"/>
      <xsl:text>&#9;Гарнитура=</xsl:text><xsl:value-of select="translate($run/*[local-name()='latin']/@typeface,'&#9;&#10;&#13;','   ')"/>
      <xsl:text>&#9;Поворот=</xsl:text><xsl:value-of select="$pt/@rot"/>
      <xsl:text>&#9;Выравнивание=</xsl:text><xsl:value-of select="(.//*[local-name()='pPr'])[1]/@algn"/>
      <xsl:text>&#9;Родитель=</xsl:text><xsl:value-of select="../*[local-name()='nvGrpSpPr']/*[local-name()='cNvPr']/@id"/>
      <xsl:text>&#9;Описание=</xsl:text><xsl:value-of select="translate($id/@descr,'&#9;&#10;&#13;','   ')"/>
      <xsl:text>&#10;</xsl:text>
    </xsl:for-each>
  </xsl:template>
  <xsl:template match="text()|*"/>
</xsl:stylesheet>
