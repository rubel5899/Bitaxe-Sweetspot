package com.ravqora.bitaxe

data class Device(
    val ip: String,
    val name: String = "Bitaxe",
    val model: String = "",
    val hashrate: String = "",
    val temp: String = "",
    val power: String = ""
)
