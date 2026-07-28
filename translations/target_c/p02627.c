#include <stdio.h>

int main() {
    char a = getchar();
    putchar(('A' <= a && a <= 'Z')? 'A' : 'a');
    return 0;
}
