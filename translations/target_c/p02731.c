#include <stdio.h>

int main(void) {
    int L;
    scanf("%d", &L);
    printf("%.10f", (double)(L*L*L)/27.0);
    return 0;
}
