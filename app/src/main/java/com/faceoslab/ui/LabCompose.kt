package com.faceoslab.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.faceoslab.R

@Composable
internal fun LabButton(onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true,
                       primary: Boolean = true, content: @Composable RowScope.() -> Unit) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val focused by source.collectIsFocusedAsState()
    val fill = colorResource(if (primary && pressed) R.color.classroom_pressed else if (primary) R.color.classroom_accent else R.color.classroom_accent_soft)
    val ink = colorResource(if (primary) R.color.classroom_on_accent else R.color.classroom_ink)
    Button(onClick, modifier.alpha(if (enabled) 1f else .4f), enabled = enabled,
        shape = RoundedCornerShape(dimensionResource(R.dimen.lab_button_radius)),
        border = if (focused) BorderStroke(1.dp,colorResource(R.color.classroom_accent)) else null,
        colors = ButtonDefaults.buttonColors(containerColor=fill,contentColor=ink,disabledContainerColor=fill,disabledContentColor=ink),
        interactionSource = source, content = content)
}

@Composable
internal fun GroupSurface(content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxWidth(), shape=RoundedCornerShape(dimensionResource(R.dimen.lab_card_radius)),
        color=colorResource(R.color.classroom_card), border=BorderStroke(1.dp,colorResource(R.color.classroom_line))) {
        Column(content = content)
    }
}

@Composable
internal fun EntryRow(title: String, detail: String, enabled: Boolean = true, divider: Boolean = false, onClick: () -> Unit) {
    if (divider) HorizontalDivider(Modifier.padding(start=16.dp), thickness=dimensionResource(R.dimen.lab_hairline),color=colorResource(R.color.classroom_line))
    Row(Modifier.fillMaxWidth().clickable(enabled = enabled,role=Role.Button,onClick=onClick)
        .alpha(if(enabled) 1f else .4f).padding(16.dp), verticalAlignment=Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title,fontWeight=FontWeight.SemiBold,fontSize=16.sp)
            Text(detail,style=MaterialTheme.typography.bodySmall,color=colorResource(R.color.classroom_secondary))
        }
        Icon(painterResource(R.drawable.lab_back),null,Modifier.size(16.dp).rotate(180f),tint=colorResource(R.color.classroom_secondary))
    }
}
