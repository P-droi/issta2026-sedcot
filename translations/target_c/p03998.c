#include <stdio.h>
#include <stdlib.h>

int main(void) {
    char str[3][512];
    char *p[3];
    int i,next;
    
    for(i=0;i<3;i++){
        p[i] = fgets(str[i], 512, stdin);
    }
    

    i = 0;
    while(((*(p[i]) >= 'a') && (*(p[i]) <= 'c'))) {
        p[i]++;
        i = p[i][-1] - 'a';
    }
    printf("%c\n", 'A'+i);

    return 0;
}
