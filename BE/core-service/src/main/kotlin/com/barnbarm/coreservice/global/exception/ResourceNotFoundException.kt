package com.barnbarm.coreservice.global.exception

import com.barnbarm.coreservice.global.response.ErrorCode

class ResourceNotFoundException : BusinessException(ErrorCode.RESOURCE_NOT_FOUND)
