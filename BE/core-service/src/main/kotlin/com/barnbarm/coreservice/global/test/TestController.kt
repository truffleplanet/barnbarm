package com.barnbarm.coreservice.global.test

import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.DeleteMapping
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController

@RestController
@RequestMapping("/test")
class TestController(
    private val testService: TestService,
) {

    @GetMapping("/{id}")
    fun getItem(@PathVariable id: Long) = testService.getItem(id)

    @ResponseStatus(HttpStatus.CREATED)
    @PostMapping
    fun createItem(@RequestParam name: String) = testService.createItem(name)

    @ResponseStatus(HttpStatus.NO_CONTENT)
    @DeleteMapping("/{id}")
    fun deleteItem(@PathVariable id: Long) = testService.deleteItem(id)
}
