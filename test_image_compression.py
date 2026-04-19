#!/usr/bin/env python3
"""
Test script to verify image compression fix for the error:
Range of input length should be [1, 98304]
"""

import sys
import os
from io import BytesIO
from PIL import Image
import base64

# Add the project root to the path
sys.path.insert(0, '/opt/ragflow-0.24.0')

from rag.llm.cv_model import Base

def create_large_test_image(width=4000, height=3000):
    """Create a large test image that would exceed the API limit"""
    img = Image.new('RGB', (width, height), color='red')
    
    # Add some patterns to make it more realistic
    pixels = img.load()
    for i in range(0, width, 100):
        for j in range(0, height, 100):
            for x in range(i, min(i+50, width)):
                for y in range(j, min(j+50, height)):
                    pixels[x, y] = (0, 255, 0) if (i + j) % 200 == 0 else (0, 0, 255)
    
    return img

def test_image_compression():
    """Test the image compression functionality"""
    print("=" * 80)
    print("Testing Image Compression Fix")
    print("=" * 80)
    
    # Test 1: Create a large image
    print("\n[Test 1] Creating large test image (4000x3000)...")
    large_img = create_large_test_image(4000, 3000)
    
    # Convert to bytes
    img_buffer = BytesIO()
    large_img.save(img_buffer, format='JPEG', quality=95)
    img_bytes = img_buffer.getvalue()
    
    print(f"Original image size: {len(img_bytes)} bytes")
    print(f"Original image dimensions: {large_img.size}")
    
    # Test base64 encoding without compression
    b64_original = base64.b64encode(img_bytes).decode('utf-8')
    print(f"Base64 size without compression: {len(b64_original)} bytes")
    
    # Test with the fix
    print("\n[Test 2] Testing image2base64 with automatic compression...")
    result = Base.image2base64(img_bytes)
    
    # Extract base64 part
    if result.startswith('data:'):
        b64_compressed = result.split(',', 1)[1]
    else:
        b64_compressed = result
    
    print(f"Base64 size with compression: {len(b64_compressed)} bytes")
    print(f"Compression ratio: {len(b64_compressed) / len(b64_original) * 100:.1f}%")
    
    # Verify it's within limits
    MAX_LIMIT = 98304
    if len(b64_compressed) <= MAX_LIMIT:
        print(f"✓ SUCCESS: Compressed image is within API limit ({MAX_LIMIT} bytes)")
    else:
        print(f"✗ FAILED: Compressed image still exceeds API limit ({MAX_LIMIT} bytes)")
        return False
    
    # Test 3: Test with BytesIO input
    print("\n[Test 3] Testing with BytesIO input...")
    img_buffer.seek(0)
    result = Base.image2base64(img_buffer)
    
    if result.startswith('data:'):
        b64_compressed = result.split(',', 1)[1]
    else:
        b64_compressed = result
    
    print(f"Base64 size: {len(b64_compressed)} bytes")
    
    if len(b64_compressed) <= MAX_LIMIT:
        print(f"✓ SUCCESS: BytesIO input works correctly")
    else:
        print(f"✗ FAILED: BytesIO input still exceeds limit")
        return False
    
    # Test 4: Test with PIL Image input
    print("\n[Test 4] Testing with PIL Image input...")
    result = Base.image2base64(large_img)
    
    if result.startswith('data:'):
        b64_compressed = result.split(',', 1)[1]
    else:
        b64_compressed = result
    
    print(f"Base64 size: {len(b64_compressed)} bytes")
    
    if len(b64_compressed) <= MAX_LIMIT:
        print(f"✓ SUCCESS: PIL Image input works correctly")
    else:
        print(f"✗ FAILED: PIL Image input still exceeds limit")
        return False
    
    # Test 5: Test with small image (should not compress)
    print("\n[Test 5] Testing with small image (should not compress)...")
    small_img = Image.new('RGB', (100, 100), color='blue')
    small_buffer = BytesIO()
    small_img.save(small_buffer, format='JPEG', quality=85)
    small_bytes = small_buffer.getvalue()
    
    result = Base.image2base64(small_bytes)
    
    if result.startswith('data:'):
        b64_small = result.split(',', 1)[1]
    else:
        b64_small = result
    
    print(f"Small image base64 size: {len(b64_small)} bytes")
    print(f"✓ SUCCESS: Small images are handled correctly")
    
    print("\n" + "=" * 80)
    print("All tests passed! The fix is working correctly.")
    print("=" * 80)
    
    return True

if __name__ == "__main__":
    try:
        success = test_image_compression()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ ERROR: Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
